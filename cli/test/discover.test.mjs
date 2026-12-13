import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { mkdtemp, writeFile } from "node:fs/promises";
import { createServer } from "node:http";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { after, before, test } from "node:test";
import { fileURLToPath } from "node:url";

const root = dirname(dirname(fileURLToPath(import.meta.url)));
let server, api, input, jobs, keys, balance, resumeHeaders;

const concepts = [
  { name: "cat", categories: { animal: 2 }, frames_seen: 2, example_phrases: ["two cats"], verified: null },
  { name: "chicken wing", categories: { food: 1 }, frames_seen: 1, example_phrases: ["fried chicken wings"], verified: false },
  { name: "couch", categories: { furniture: 1 }, frames_seen: 1, example_phrases: ["a couch"], verified: true },
];

before(async () => {
  jobs = new Map(); keys = new Map(); balance = 1000; resumeHeaders = [];
  server = createServer((req, res) => {
    const json = (body, status = 200) => res.writeHead(status, { "content-type": "application/json" }).end(JSON.stringify(body));
    let data = "";
    req.on("data", (c) => (data += c));
    req.on("end", () => {
      let body = {}; try { body = data ? JSON.parse(data) : {}; } catch {}
      if (req.url === "/v1/estimates") {
        const max = body.kind === "discover" ? body.frames * 10 : body.frames;
        return json({ max_credits: max, balance, affordable: balance >= max, config: body });
      }
      if (req.url.startsWith("/v1/jobs?request_key=")) {
        resumeHeaders.push(req.headers["x-spyglass-resume-sequence"]);
        const key = decodeURIComponent(req.url.slice("/v1/jobs?request_key=".length));
        return json({ job: keys.has(key) ? jobs.get(keys.get(key)) : null });
      }
      if (req.url === "/v1/jobs" && req.method === "POST") {
        resumeHeaders.push(req.headers["x-spyglass-resume-sequence"]);
        const key = req.headers["idempotency-key"];
        if (keys.has(key)) return json(jobs.get(keys.get(key)));
        const id = `job_${jobs.size + 1}`;
        const job = { id, state: "uploading", reserved: body.kind === "discover" ? body.frames * 10 : body.frames,
          used: null, error: null, report: null, config: body };
        jobs.set(id, job); keys.set(key, id);
        return json(job, 201);
      }
      const match = req.url.match(/^\/v1\/jobs\/(job_\d+)(\/files\/.+|\/start|\/result(\/.+)?)?$/);
      if (match) {
        const job = jobs.get(match[1]);
        if (match[2]?.startsWith("/files/")) return json({ ok: true });
        if (match[2] === "/start") {
          job.state = "completed";
          if (job.config.kind === "discover") {
            job.used = 20;
            job.report = { kind: "discover", sampled_frames: 2, credits: 20, images: 20, concepts, failures: [] };
          } else {
            job.used = job.reserved;
            job.report = { images: job.reserved, objects: job.config.objects.length, failures: [] };
          }
          return json(job);
        }
        if (match[2] === "/result") return json({ files: ["report.json"] });
        if (match[2]?.startsWith("/result/")) return res.writeHead(200).end("{}");
        return json(job);
      }
      return json({ error: { code: "not_found", message: "missing" } }, 404);
    });
  });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  api = `http://127.0.0.1:${server.address().port}`;
  const dir = await mkdtemp(join(tmpdir(), "spyglass-cli-test-"));
  input = join(dir, "a.jpg");
  await writeFile(input, "abc");
});
after(() => server.close());

function run(args) {
  return new Promise((resolve, reject) => {
    const child = spawn(process.execPath, [join(root, "dist/index.js"), ...args], {
      cwd: root, env: { ...process.env, SPYGLASS_API: api, SPYGLASS_TOKEN: "test-token" },
      stdio: ["ignore", "pipe", "pipe"],
    });
    let stdout = "", stderr = "";
    child.stdout.setEncoding("utf8").on("data", (c) => { stdout += c; });
    child.stderr.setEncoding("utf8").on("data", (c) => { stderr += c; });
    child.once("error", reject);
    child.once("close", (code) => resolve({ code, stdout, stderr }));
  });
}

test("discover prints concepts with categories and verified state", async () => {
  const result = await run(["discover", input, "--frames", "5", "--max-credits", "50"]);
  assert.equal(result.code, 0, result.stderr);
  const data = JSON.parse(result.stdout);
  assert.deepEqual(data.concepts.map((c) => c.name), ["cat", "chicken wing", "couch"]);
  assert.equal(data.credits_used, 20);
  const again = await run(["discover", input, "--frames", "5", "--max-credits", "50"]);
  assert.equal(JSON.parse(again.stdout).id, data.id, "same command resumes, never double-bills");
  assert.ok(resumeHeaders.length > 0 && resumeHeaders.every((h) => h === "1"), "CLI opts into sequence resolution on create and lookup");
});

test("estimate --objects auto shows discover + annotate + total", async () => {
  const result = await run(["estimate", input, "--objects", "auto", "--frames", "30", "--discover-frames", "5"]);
  assert.equal(result.code, 0, result.stderr);
  const data = JSON.parse(result.stdout);
  assert.equal(data.discover_max_credits, 50);
  assert.equal(data.annotate_max_credits, 30);
  assert.equal(data.max_credits, 80);
});

test("annotate --objects auto discovers, skips verified-absent, annotates within budget", async () => {
  const dir = await mkdtemp(join(tmpdir(), "spyglass-cli-out-"));
  const output = join(dir, "dataset");
  const result = await run(["annotate", input, "--objects", "auto", "--frames", "30",
    "--discover-frames", "5", "--max-credits", "80", "--output", output]);
  assert.equal(result.code, 0, result.stderr + result.stdout);
  const data = JSON.parse(result.stdout);
  assert.deepEqual(data.discovered_objects, ["cat", "couch"]);
  const annotateJob = [...jobs.values()].find((j) => j.config.objects?.includes("cat"));
  assert.deepEqual(annotateJob.config.objects, ["cat", "couch"]);
});

test("annotate --objects auto refuses when the total exceeds --max-credits", async () => {
  const before = jobs.size;
  const result = await run(["annotate", input, "--objects", "auto", "--frames", "30",
    "--discover-frames", "5", "--max-credits", "79", "--output", join(tmpdir(), "spyglass-never")]);
  assert.equal(result.code, 4);
  assert.equal(JSON.parse(result.stdout).error.code, "over_max_cost");
  assert.equal(jobs.size, before, "nothing was created or charged");
});

test("annotate --objects auto refuses upfront when balance covers discovery but not both legs", async () => {
  balance = 60; // discovery up to 40 + annotation up to 30 = 70 > 60, cap 80 allows it
  const before = jobs.size;
  const result = await run(["annotate", input, "--objects", "auto", "--frames", "30",
    "--discover-frames", "4", "--max-credits", "80", "--output", join(tmpdir(), "spyglass-never-2")]);
  assert.equal(result.code, 4, result.stdout + result.stderr);
  assert.equal(JSON.parse(result.stdout).error.code, "insufficient_credits");
  assert.equal(jobs.size, before, "nothing was created or charged");
  balance = 1000;
});

test("annotate --objects auto resumes a paid discovery without demanding its balance again", async () => {
  balance = 30; // only the annotation leg; discovery from the earlier test is already paid
  const dir = await mkdtemp(join(tmpdir(), "spyglass-cli-out-"));
  const result = await run(["annotate", input, "--objects", "auto", "--frames", "30",
    "--discover-frames", "5", "--max-credits", "80", "--output", join(dir, "dataset")]);
  assert.equal(result.code, 0, result.stdout + result.stderr);
  assert.deepEqual(JSON.parse(result.stdout).discovered_objects, ["cat", "couch"]);
  balance = 1000;
});
