/** What scripts and agents read without a TTY: stdout, stderr and exit code of the work commands.
 *  fixtures/contract.json was recorded from main. To record again from another build:
 *  SPYGLASS_RECORD=/path/to/dist/index.js node --test test/contract.test.mjs */
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";
import { mkdtemp, rm } from "node:fs/promises";
import { createServer } from "node:http";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { after, before, test } from "node:test";
import { fileURLToPath } from "node:url";

const CLI = process.env.SPYGLASS_RECORD ?? fileURLToPath(new URL("../dist/index.js", import.meta.url));
const FIXTURE = new URL("fixtures/contract.json", import.meta.url);
const job = { id: "job_1", state: "completed", reserved_micro: 2_000, used_micro: 2_000, reserved_usd: 0.002, used_usd: 0.002, error: null, config: { frames: 1 },
  report: { images: 1, objects: 2, failures: [], preview: "preview.jpg",
    split: { status: "unsplit", evaluation_ready: false, recommended_strategy: "group_by_source",
      group_key: "source_index", source_count: 1, sources: [{ source_index: 0, source: "a.jpg", images: 1 }] } } };
const concepts = [{ name: "cat", categories: { animal: 1 }, frames_seen: 1, example_phrases: [], verified: null }];
const sampling = { requested_interval_seconds: 1, effective_interval_seconds: 2, interval_honoured: false,
  reason: "max_frames budget", budget_frames: 11, allocated_frames: 11, produced_frames: 11,
  per_source: [{ source: "a.mp4", source_index: 0, kind: "video", duration_seconds: 20,
    frames_allocated: 10, effective_interval_seconds: 2, interval_honoured: false, reason: "max_frames budget" }] };
let server, api, home, found = concepts, withSplit = true, withSampling = false, lastKind = "annotate", stuck = false, discoverMax = 0;

before(async () => {
  home = await mkdtemp(join(tmpdir(), "spyglass-contract-"));
  writeFileSync(join(home, "a.jpg"), "abc");
  server = createServer((req, res) => {
    let data = "";
    req.on("data", (c) => (data += c));
    req.on("end", () => {
      const json = (body, status = 200) => res.writeHead(status, { "content-type": "application/json" }).end(JSON.stringify(body));
      const body = req.headers["content-type"] === "application/json" ? JSON.parse(data) : {};
      const path = req.url.split("?")[0];
      if (path === "/v1/estimates") {
        const max = body.kind === "discover" ? (body.included ? discoverMax : 250_000) : body.frames > 500 ? 10_000_000 : 2_000;
        return json({ max_cost_micro: max, max_cost_usd: max / 1_000_000, balance_micro: 20_000_000,
          balance_usd: 20, affordable: max <= 20_000_000,
          breakdown: { video_frames: 0, images: body.kind === "discover" ? 0 : 1,
            sampled_frames: body.kind === "discover" ? body.frames : 0, discovery_micro: 0 } });
      }
      if (path === "/v1/jobs" && req.method === "POST") {
        lastKind = body.kind ?? "annotate";
        if (body.max_cost_micro < 1) return json({ error: { code: "over_max_cost", message: "Too costly." } }, 402);
        const base = { ...(withSplit ? job.report : { ...job.report, split: undefined }), ...(withSampling ? { sampling } : {}) };
        const report = body.kind === "discover" ? { ...base, split: undefined, kind: "discover", concepts: found } : base;
        return json({ ...job, report });
      }
      if (path === "/v1/jobs") return json(req.url.includes("request_key") ? { job: null } : { jobs: [job] });
      if (path === "/v1/jobs/job_1/result") return json({ files: ["report.json", "preview.jpg"] });
      if (path.startsWith("/v1/jobs/job_1/result/")) return res.writeHead(200).end("{}");
      if (path === "/v1/jobs/job_1") {
        if (stuck) return json({ ...job, state: "queued", used_micro: null, report: null });
        const base = { ...(withSplit && lastKind !== "discover" ? job.report : { ...job.report, split: undefined }), ...(withSampling ? { sampling } : {}) };
        return json({ ...job, report: { ...base, kind: "discover", concepts: found } });
      }
      if (path === "/v1/jobs/job_1/cancel") return json({ ...job, state: "cancelled", used_micro: 0, used_usd: 0 });
      return json({ error: { code: "not_found", message: "Unknown job." } }, 404);
    });
  });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  api = `http://127.0.0.1:${server.address().port}`;
});
after(async () => { server.close(); await rm(home, { recursive: true, force: true }); });

const run = (args, env = {}) => new Promise((resolve) => {
  const child = spawn(process.execPath, [CLI, "--api", api, ...args],
    { cwd: home, env: { HOME: home, XDG_CONFIG_HOME: home, SPYGLASS_TOKEN: "token", ...env } });
  let stdout = "", stderr = "";
  child.stdout.on("data", (c) => (stdout += c));
  child.stderr.on("data", (c) => (stderr += c));
  // Measured stage seconds are real clock readings; the fixture pins their
  // presence and shape, not their values. Deterministic sampling seconds
  // (requested/effective interval, source duration) keep their values.
  const stable = (text) => text.replaceAll(home, "<home>").replaceAll(api, "<api>").replace(/elapsed_seconds":\d+/g, 'elapsed_seconds":0').replace(/"mtime":[\d.]+/g, '"mtime":0').replace(/"(?!(?:requested_interval|effective_interval|duration)_seconds")(\w+_seconds)":[\d.]+/g, '"$1":0');
  child.on("close", (code) => resolve({ code, stdout: stable(stdout), stderr: stable(stderr) }));
});

test("work commands without a TTY answer exactly as on main", async () => {
  const auto = ["a.jpg", "--objects", "auto"];
  const cases = {
    estimate: ["estimate", "a.jpg", "--objects", "cat"],
    estimateAuto: ["estimate", ...auto],
    discover: ["discover", "a.jpg", "--max-cost", "0.25"],
    annotate: ["annotate", "a.jpg", "--objects", "cat", "--max-cost", "0.01", "--output", "one"],
    annotateAuto: ["annotate", ...auto, "--max-cost", "0.01", "--output", "two"],
    annotateNoWait: ["annotate", "a.jpg", "--objects", "cat", "--max-cost", "0.01", "--no-wait"],
    overCap: ["annotate", ...auto, "--frames", "900", "--max-cost", "0.01"],
    noMaxCost: ["annotate", "a.jpg", "--objects", "cat"],
    badNumber: ["estimate", "a.jpg", "--objects", "cat", "--frames", "no"],
    missingInput: ["estimate", "nothing.mp4", "--objects", "cat"],
    jobs: ["jobs"],
    status: ["status", "job_1"],
    unknownJob: ["status", "job_9"],
    download: ["download", "job_1", "--output", "three"],
    cancel: ["cancel", "job_1"],
  };
  const results = {};
  for (const [name, args] of Object.entries(cases)) results[name] = await run(args);
  found = [];
  results.nothingFound = await run(["annotate", ...auto, "--max-cost", "0.01", "--output", "four"]);
  if (process.env.SPYGLASS_RECORD) return writeFileSync(FIXTURE, JSON.stringify(results, null, 2) + "\n");
  assert.deepEqual(results, JSON.parse(readFileSync(FIXTURE, "utf8")));
});

test("unsplit state reaches the agent in JSON and the human summary in one line", async () => {
  const json = await run(["annotate", "a.jpg", "--objects", "cat", "--max-cost", "0.01", "--output", "unsplit-json"]);
  assert.equal(json.code, 0, json.stderr);
  assert.deepEqual(JSON.parse(json.stdout).report.split, job.report.split);
  const human = await run(["--no-json", "annotate", "a.jpg", "--objects", "cat", "--max-cost", "0.01", "--output", "unsplit-human"]);
  assert.equal(human.code, 0, human.stderr);
  assert.equal(human.stdout.match(/Unsplit dataset\. Split by source before evaluation\./g)?.length, 1, human.stdout);
});

test("an old report without split neither crashes nor gains a false warning", async () => {
  withSplit = false;
  try {
    const human = await run(["--no-json", "annotate", "a.jpg", "--objects", "cat", "--max-cost", "0.01", "--output", "old-report"]);
    assert.equal(human.code, 0, human.stderr);
    assert.doesNotMatch(human.stdout, /Unsplit dataset/);
    const json = await run(["annotate", "a.jpg", "--objects", "cat", "--max-cost", "0.01", "--output", "old-report-json"]);
    assert.equal(json.code, 0, json.stderr);
    assert.equal(JSON.parse(json.stdout).report.split, undefined);
  } finally { withSplit = true; }
});

test("local wait timeout on the auto discovery leg says re-run the same command, never download", async () => {
  stuck = true; discoverMax = 250_000; // the real included-discovery hold
  try {
    const { code, stdout } = await run(["annotate", "a.jpg", "--objects", "auto", "--max-cost", "0.26", "--output", "stuck-auto"],
      { SPYGLASS_WAIT_MINUTES: "0.01" });
    assert.equal(code, 5, stdout);
    const error = JSON.parse(stdout).error;
    assert.equal(error.code, "still_running");
    assert.match(error.message, /re-run the same annotate --objects auto command/);
    assert.match(error.message, /Do not download the discovery job/);
    assert.match(error.message, /not cancelled/);
    assert.equal(error.next, "spyglass status job_1");
  } finally { stuck = false; discoverMax = 0; }
});

test("a widened interval warns before download and rides the final JSON", async () => {
  withSampling = true;
  try {
    const json = await run(["annotate", "a.jpg", "--objects", "cat", "--interval", "1",
      "--frames", "11", "--max-cost", "0.01", "--output", "sampling-json"]);
    assert.equal(json.code, 0, json.stderr);
    const summary = JSON.parse(json.stdout);
    assert.deepEqual(summary.sampling, sampling);
    assert.equal(summary.report.sampling.effective_interval_seconds, 2);
    // The structured warning is a progress event on stderr, emitted before
    // the dataset download events, not buried in the final summary alone.
    const warned = json.stderr.indexOf("interval_not_honoured");
    assert.ok(warned >= 0, json.stderr);
    assert.match(json.stderr, /"requested_interval_seconds":1/);
    assert.match(json.stderr, /"effective_interval_seconds":2/);
    assert.match(json.stderr, /"reason":"max_frames budget"/);
    const downloading = json.stderr.indexOf('"event":"download"');
    assert.ok(downloading === -1 || warned < downloading, json.stderr);
    const human = await run(["--no-json", "annotate", "a.jpg", "--objects", "cat", "--interval", "1",
      "--frames", "11", "--max-cost", "0.01", "--output", "sampling-human"]);
    assert.equal(human.code, 0, human.stderr);
    assert.match(human.stdout, /Warning: requested interval 1s was not honoured; effective spacing 2s \(max_frames budget\)\./);
    assert.match(human.stderr, /requested interval 1s was not honoured/);
  } finally { withSampling = false; }
});
