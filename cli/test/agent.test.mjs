import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { createServer } from "node:http";
import { dirname, join } from "node:path";
import { after, before, test } from "node:test";
import { fileURLToPath } from "node:url";

const root = dirname(dirname(fileURLToPath(import.meta.url)));
let server, api;

before(async () => {
  server = createServer((req, res) => {
    const json = (body) => res.writeHead(200, { "content-type": "application/json" }).end(JSON.stringify(body));
    if (req.headers.authorization !== "Bearer test-token") return res.writeHead(401, { "content-type": "application/json" })
      .end(JSON.stringify({ error: { code: "not_authenticated", message: "bad token" } }));
    if (req.url === "/v1/me") return json({ email: "a@example.com" });
    if (req.url === "/v1/credits") return json({ balance: 42, unit: "image", history: [] });
    if (req.url === "/v1/jobs") return json({ jobs: [{ id: "job_1", state: "processing", reserved: 5, used: null, error: null, report: null }] });
    return res.writeHead(404).end(JSON.stringify({ error: { code: "not_found", message: "missing" } }));
  });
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
  assert.equal(limits.balance, 42);
  assert.equal(limits.active_jobs, 1);
  assert.deepEqual(limits.active_job_ids, ["job_1"]);
  const doctor = await run(["doctor"]);
  assert.equal(doctor.code, 0);
  const checks = JSON.parse(doctor.stdout);
  assert.equal(checks.authenticated, true);
  assert.equal(checks.email, "a@example.com");
});
