import assert from "node:assert/strict";
import { execFileSync, spawn } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { readFile } from "node:fs/promises";
import { createServer } from "node:http";
import { createServer as createHttpsServer } from "node:https";
import { connect } from "node:net";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { after, before, test } from "node:test";
import { fileURLToPath } from "node:url";

const root = dirname(dirname(fileURLToPath(import.meta.url)));
let server, api;

function handler(req, res) {
  const json = (body) => res.writeHead(200, { "content-type": "application/json" }).end(JSON.stringify(body));
  if (req.url === "/") return json({ service: "spyglass API", version: "v1" });
  if (req.headers.authorization !== "Bearer test-token") return res.writeHead(401, { "content-type": "application/json" })
    .end(JSON.stringify({ error: { code: "not_authenticated", message: "bad token" } }));
  if (req.url === "/v1/estimates") return json({ max_cost_micro: 2_000, balance_micro: 42_000_000, breakdown: { video_frames: 0, images: 1 } });
  if (req.url === "/v1/me") return json({ email: "a@example.com" });
  if (req.url === "/v1/balance") return json({ balance_micro: 42_000_000, balance_usd: 42, unit: "micro_usd", history: [] });
  if (req.url === "/v1/jobs?active=1") return json({ jobs: [{ id: "job_1", state: "processing", reserved_micro: 10_000, used_micro: null, reserved_usd: 0.01, used_usd: null, error: null, report: null }] });
  return res.writeHead(404).end(JSON.stringify({ error: { code: "not_found", message: "missing" } }));
}

before(async () => {
  server = createServer(handler);
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  api = `http://127.0.0.1:${server.address().port}`;
});
after(() => server.close());

function run(args, env = {}) {
  return new Promise((resolve, reject) => {
    const child = spawn(process.execPath, [join(root, "dist/index.js"), ...args], {
      cwd: root, env: { ...process.env, SPYGLASS_API: api, SPYGLASS_TOKEN: "test-token", ...env },
      stdio: ["ignore", "pipe", "pipe"],
    });
    let stdout = "", stderr = "";
    child.stdout.setEncoding("utf8").on("data", (c) => { stdout += c; });
    child.stderr.setEncoding("utf8").on("data", (c) => { stderr += c; });
    child.once("error", reject);
    child.once("close", (code) => resolve({ code, stdout, stderr }));
  });
}

test("piped output is JSON without --json; --no-json forces text", async () => {
  const piped = await run(["whoami"]);
  assert.equal(piped.code, 0);
  assert.deepEqual(JSON.parse(piped.stdout), { email: "a@example.com" });
  const text = await run(["--no-json", "whoami"]);
  assert.equal(text.stdout.trim(), "a@example.com");
});

test("errors carry code, hint and next command", async () => {
  const failed = await run(["whoami"], { SPYGLASS_TOKEN: "wrong" });
  assert.equal(failed.code, 3);
  const detail = JSON.parse(failed.stdout);
  assert.equal(detail.error.code, "not_authenticated");
  assert.match(detail.error.hint, /token/);
  assert.match(detail.error.next, /spyglass join/);
});

test("limits and doctor orient an agent in one call", async () => {
  const limits = JSON.parse((await run(["limits"])).stdout);
  assert.equal(limits.balance_micro, 42_000_000);
  assert.equal(limits.balance_usd, 42);
  assert.equal(limits.active_jobs, 1);
  assert.deepEqual(limits.active_job_ids, ["job_1"]);
  const doctor = await run(["doctor"]);
  assert.equal(doctor.code, 0);
  const checks = JSON.parse(doctor.stdout);
  assert.equal(checks.authenticated, true);
  assert.equal(checks.email, "a@example.com");
});

test("usage errors are JSON in JSON mode, text with --no-json", async () => {
  const missing = await run(["--json", "status"]);
  assert.equal(missing.code, 2);
  assert.equal(JSON.parse(missing.stdout).error.code, "usage");
  assert.match(JSON.parse(missing.stdout).error.message, /missing required argument/);
  const badOption = await run(["annotate", "x.jpg", "--frames", "0"]);
  assert.equal(badOption.code, 2);
  assert.equal(JSON.parse(badOption.stdout).error.code, "usage");
  const text = await run(["--no-json", "status"]);
  assert.equal(text.code, 2);
  assert.equal(text.stdout, "");
  assert.match(text.stderr, /missing required argument/);
});

test("doctor separates reachability from login", async () => {
  const noToken = await run(["doctor"], { SPYGLASS_TOKEN: "" });
  const checks = JSON.parse(noToken.stdout);
  assert.equal(checks.reachable, true);
  assert.equal(checks.authenticated, false);
  const down = await run(["--api", "http://127.0.0.1:59999", "doctor"], { SPYGLASS_TOKEN: "" });
  const downChecks = JSON.parse(down.stdout);
  assert.equal(downChecks.reachable, false);
  assert.equal(downChecks.authenticated, false);
  // The cause is surfaced, not swallowed: DNS resolved, connection refused.
  assert.deepEqual(downChecks.dns, { hostname: "127.0.0.1", addresses: ["127.0.0.1"] });
  assert.match(downChecks.problem, /ECONNREFUSED/);
});

test("doctor accepts an IPv6 literal API address", async () => {
  const v6 = createServer(handler);
  await new Promise((resolve) => v6.listen(0, "::1", resolve));
  try {
    const doctor = await run(["--api", `http://[::1]:${v6.address().port}`, "doctor"]);
    assert.equal(doctor.code, 0, doctor.stdout + doctor.stderr);
    const checks = JSON.parse(doctor.stdout);
    assert.equal(checks.reachable, true);
    assert.equal(checks.authenticated, true);
    // No DNS query for a literal: brackets stripped, address reported as-is.
    assert.deepEqual(checks.dns, { hostname: "::1", addresses: ["::1"] });
  } finally {
    v6.close();
  }
});

test("doctor trusts the HTTP probe when local DNS fails but a proxy resolves", async (t) => {
  // fetch only honors env proxies from Node 24 (--use-env-proxy); older Nodes cannot
  // reproduce the proxied-resolution scenario this guards.
  if (Number(process.versions.node.split(".")[0]) < 24) return t.skip("env proxy needs Node >= 24");
  const dir = mkdtempSync(join(tmpdir(), "spyglass-doctor-"));
  execFileSync("openssl", ["req", "-x509", "-newkey", "rsa:2048", "-keyout", join(dir, "key.pem"),
    "-out", join(dir, "cert.pem"), "-days", "1", "-nodes", "-subj", "/CN=spyglass-test.invalid"],
    { stdio: "ignore" });
  const tls = createHttpsServer(
    { key: readFileSync(join(dir, "key.pem")), cert: readFileSync(join(dir, "cert.pem")) }, handler);
  await new Promise((resolve) => tls.listen(0, "127.0.0.1", resolve));
  const proxy = createServer((req, res) => res.writeHead(502).end());
  proxy.on("connect", (req, socket, head) => {
    const upstream = connect(tls.address().port, "127.0.0.1", () => {
      socket.write("HTTP/1.1 200 Connection Established\r\n\r\n");
      if (head?.length) upstream.write(head);
      upstream.pipe(socket); socket.pipe(upstream);
    });
    upstream.on("error", () => socket.destroy());
  });
  await new Promise((resolve) => proxy.listen(0, "127.0.0.1", resolve));
  const proxyUrl = `http://127.0.0.1:${proxy.address().port}`;
  // A >63-char label fails local lookup deterministically, even behind wildcard
  // resolvers, while a proxy CONNECT still carries the name to the far side.
  const host = `${"a".repeat(64)}.invalid`;
  try {
    const doctor = await run(["--api", `https://${host}`, "doctor"], {
      NODE_OPTIONS: "--use-env-proxy",
      HTTPS_PROXY: proxyUrl, https_proxy: proxyUrl, HTTP_PROXY: proxyUrl, http_proxy: proxyUrl,
      NO_PROXY: "", no_proxy: "", ALL_PROXY: "", all_proxy: "",
      NODE_TLS_REJECT_UNAUTHORIZED: "0",
    });
    assert.equal(doctor.code, 0, doctor.stdout + doctor.stderr);
    const checks = JSON.parse(doctor.stdout);
    // Local lookup fails for .invalid, yet the API answered through the proxy:
    // reachable is the verdict, DNS failure is diagnostic with a proxy hint.
    assert.equal(checks.dns.hostname, host);
    assert.equal(checks.dns.error, "ENOTFOUND");
    assert.equal(checks.reachable, true);
    assert.equal(checks.authenticated, true);
    assert.match(checks.hint, /proxy/);
  } finally {
    proxy.close(); tls.close();
    rmSync(dir, { recursive: true, force: true });
  }
});

test("doctor names both failures when DNS and the HTTP probe fail", async () => {
  const host = `${"a".repeat(64)}.invalid`;
  const doctor = await run(["--api", `https://${host}`, "doctor"], {
    HTTPS_PROXY: "", https_proxy: "", HTTP_PROXY: "", http_proxy: "",
    NO_PROXY: "", no_proxy: "", ALL_PROXY: "", all_proxy: "", NODE_USE_ENV_PROXY: "0",
  });
  assert.notEqual(doctor.code, 0);
  const checks = JSON.parse(doctor.stdout);
  assert.equal(checks.reachable, false);
  assert.equal(checks.dns.error, "ENOTFOUND");
  assert.match(checks.problem, /Cannot reach/);
  assert.match(checks.problem, /Local DNS lookup also failed \(ENOTFOUND for a{64}\.invalid\)/);
});

test("network errors name the underlying cause", async () => {
  const refused = await run(["--api", "http://127.0.0.1:59999", "whoami"]);
  assert.equal(refused.code, 1);
  const detail = JSON.parse(refused.stdout);
  assert.equal(detail.error.code, "network");
  assert.match(detail.error.message, /Cannot reach http:\/\/127\.0\.0\.1:59999 \(ECONNREFUSED/);
  assert.match(detail.error.hint, /refused/);
  assert.equal(detail.error.next, "spyglass doctor");
});

test("CLI version comes from package metadata", async () => {
  const pkg = JSON.parse(await readFile(join(root, "package.json"), "utf8"));
  const version = await run(["--version"]);
  assert.equal(version.code, 0);
  assert.equal(version.stdout.trim(), pkg.version);
});

test("direct file URLs cannot target loopback, private IPs, or localhost aliases", async () => {
  for (const url of ["http://127.0.0.1/photo.jpg", "http://192.168.1.20/photo.jpg", "http://[::1]/photo.jpg", "http://service.localhost/photo.jpg"]) {
    const result = await run(["estimate", url, "--objects", "cat"]);
    assert.equal(result.code, 2, url);
    assert.equal(JSON.parse(result.stdout).error.code, "unsafe_url", url);
  }
});

test("ignored file names cannot drive the terminal or forge lines", async () => {
  const folder = mkdtempSync(join(tmpdir(), "spyglass-names-"));
  const hostile = "a\u001b[2J\r\n\u009b\u202e.txt";
  try {
    writeFileSync(join(folder, "frame.jpg"), "x");
    writeFileSync(join(folder, hostile), "x");
    const raw = /[\u001b\r\u009b\u202e]/;
    const text = await run(["--no-json", "estimate", folder, "--objects", "screw"]);
    assert.equal(text.code, 0);
    assert.doesNotMatch(text.stderr, raw);
    assert.equal(text.stderr.trimEnd().split("\n").length, 1);
    assert.ok(text.stderr.includes("a\\u001b[2J\\u000d\\u000a\\u009b\\u202e.txt"));
    const piped = await run(["estimate", folder, "--objects", "screw"]);
    assert.doesNotMatch(piped.stderr, raw);
    assert.deepEqual(JSON.parse(piped.stderr).ignored, [hostile]);
  } finally {
    rmSync(folder, { recursive: true, force: true });
  }
});
