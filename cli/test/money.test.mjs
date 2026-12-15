/** Human money display: whole cents, rounded by what the number promises. */
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { mkdtemp, rm, writeFile } from "node:fs/promises";
import { createServer } from "node:http";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { after, before, test } from "node:test";
import { fileURLToPath } from "node:url";

const CLI = fileURLToPath(new URL("../dist/index.js", import.meta.url));
let server, api, home, cost, balance, jobs;

before(async () => {
  home = await mkdtemp(join(tmpdir(), "spyglass-money-"));
  await writeFile(join(home, "a.jpg"), "abc");
  server = createServer((req, res) => {
    req.resume().on("end", () => {
      const json = (body) => res.writeHead(200, { "content-type": "application/json" }).end(JSON.stringify(body));
      if (req.url === "/v1/jobs") return json({ jobs });
      if (req.url.startsWith("/v1/jobs?request_key=")) return json({ job: null });
      json({ max_cost_micro: cost, balance_micro: balance, breakdown: { video_frames: 0, images: 1, discovery_micro: 0 } });
    });
  });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  api = `http://127.0.0.1:${server.address().port}`;
});
after(async () => { server.close(); await rm(home, { recursive: true, force: true }); });

const run = (args) => new Promise((resolve) => {
  const child = spawn(process.execPath, [CLI, "--api", api, ...args],
    { cwd: home, env: { HOME: home, XDG_CONFIG_HOME: home, SPYGLASS_TOKEN: "token" } });
  let stdout = "";
  child.stdout.on("data", (c) => (stdout += c));
  child.on("close", (code) => resolve({ code, stdout }));
});

test("settled amounts round to the nearest cent, reservations round up", async () => {
  const cases = [[83_334, "$0.08", "$0.09"], [333_334, "$0.33", "$0.34"], [250_000, "$0.25", "$0.25"],
    [20_000_000, "$20.00", "$20.00"], [2_000, "<$0.01", "$0.01"], [0, "$0.00", "$0.00"]];
  jobs = cases.flatMap(([micro], i) => [
    { id: `used_${i}`, state: "completed", used_micro: micro, reserved_micro: 0 },
    { id: `held_${i}`, state: "queued", used_micro: null, reserved_micro: micro },
  ]);
  const { stdout } = await run(["--no-json", "jobs"]);
  assert.deepEqual(stdout.trim().split("\n").map((line) => line.split("  ")[2]),
    cases.flatMap(([, round, ceil]) => [round, ceil]));
});

test("an unaffordable estimate does not show a balance that looks like enough", async () => {
  cost = 338_000; balance = 337_000;
  const { stdout } = await run(["--no-json", "estimate", "a.jpg", "--objects", "cat"]);
  assert.match(stdout, /Up to \$0\.34 .*Balance: \$0\.33\./);
});

test("insufficient balance rounds the need up and the balance down; the user's cap stays exact", async () => {
  cost = 169_000; balance = 337_000; // two legs: 338,000 needed
  const short = await run(["annotate", "a.jpg", "--objects", "auto", "--max-cost", "0.5", "--output", "one"]);
  assert.equal(JSON.parse(short.stdout).error.message,
    "This run needs up to $0.34 authorized but the balance is $0.33. Nothing was charged.");
  const over = await run(["annotate", "a.jpg", "--objects", "auto", "--max-cost", "0.333333", "--output", "two"]);
  assert.equal(JSON.parse(over.stdout).error.message,
    "This run needs up to $0.34 authorized ($0.17 net), above --max-cost $0.333333. Nothing was charged.");
});
