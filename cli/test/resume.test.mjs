/** still_running resume, end to end: interrupt the discover -> annotate chain
 *  of `--objects auto` with a short local wait budget (exit 5, job alive on
 *  the server), re-run the SAME command, and prove from server-side counters
 *  that nothing duplicated: one job per kind, one upload in total, one
 *  reservation and one settlement per job, the included-discovery refund
 *  exactly once, and the dataset delivered.
 *
 *  The mock mirrors the real API semantics this relies on (api/src/index.ts):
 *  POST /v1/jobs with a known Idempotency-Key returns the existing job and
 *  reserves nothing new; a new job starts `uploading`, files are PUT per job,
 *  /start queues it; settlement (capture + release) and the discovery refund
 *  happen exactly once, on the terminal transition. A job completes only
 *  when the test releases its kind, so the interruption is real: the CLI
 *  gives up locally while the job stays queued server-side. */
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { existsSync, writeFileSync } from "node:fs";
import { mkdtemp, rm } from "node:fs/promises";
import { createServer } from "node:http";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { after, before, test } from "node:test";
import { fileURLToPath } from "node:url";

const CLI = fileURLToPath(new URL("../dist/index.js", import.meta.url));
const DISCOVER_MICRO = 250_000; // included-discovery hold, refunded on annotate settle
const ANNOTATE_MICRO = 2_000;
const concepts = [{ name: "cat", categories: { animal: 1 }, frames_seen: 1, example_phrases: [], verified: null }];

let server, api, home, state;
const freshState = () => ({
  jobs: new Map(), byKey: new Map(), seq: 0,
  release: { discover: false, annotate: false },
  created: { discover: 0, annotate: 0 }, uploads: {}, uploadBytes: 0,
  reservations: [], captures: [], refunds: [],
});
const view = (job) => ({ id: job.id, state: job.state, reserved_micro: job.reserved,
  used_micro: job.used, reserved_usd: job.reserved / 1e6,
  used_usd: job.used === null ? null : job.used / 1e6, error: null,
  config: job.config, report: job.report });
/** Terminal transition, exactly once: capture the used amount, refund the
 *  included discovery when the linked annotate settles. */
const settle = (job) => {
  if (job.state !== "queued" || !state.release[job.kind]) return;
  job.state = "completed";
  job.used = job.kind === "discover" ? DISCOVER_MICRO : ANNOTATE_MICRO;
  job.report = job.kind === "discover"
    ? { kind: "discover", images: 1, objects: 0, failures: [], concepts }
    : { images: 1, objects: 2, failures: [], preview: "preview.jpg",
        split: { status: "unsplit", evaluation_ready: false, recommended_strategy: "group_by_source",
          group_key: "source_index", source_count: 1,
          sources: [{ source_index: 0, source: "a.jpg", images: 1 }] } };
  state.captures.push({ job: job.id, kind: job.kind, amount: job.used });
  const link = job.config.included_discovery_job;
  if (job.kind === "annotate" && link && !state.refunds.some((r) => r.discovery === link))
    state.refunds.push({ discovery: link, amount: DISCOVER_MICRO });
};

before(async () => {
  home = await mkdtemp(join(tmpdir(), "spyglass-resume-"));
  writeFileSync(join(home, "a.jpg"), "abc");
  state = freshState();
  server = createServer((req, res) => {
    const chunks = [];
    req.on("data", (c) => chunks.push(c));
    req.on("end", () => {
      const data = Buffer.concat(chunks);
      const json = (body, status = 200) =>
        res.writeHead(status, { "content-type": "application/json" }).end(JSON.stringify(body));
      const body = req.headers["content-type"] === "application/json" && data.length
        ? JSON.parse(data.toString()) : {};
      const url = new URL(req.url, "http://x");
      const path = url.pathname;
      if (path === "/v1/estimates") {
        const max = body.kind === "discover" ? DISCOVER_MICRO : ANNOTATE_MICRO;
        return json({ max_cost_micro: max, max_cost_usd: max / 1e6, balance_micro: 20_000_000,
          balance_usd: 20, affordable: true,
          breakdown: { video_frames: 0, images: body.kind === "discover" ? 0 : 1,
            sampled_frames: body.kind === "discover" ? body.frames : 0, discovery_micro: 0 } });
      }
      if (path === "/v1/balance") return json({ balance_micro: 20_000_000, balance_usd: 20 });
      if (path === "/v1/jobs" && req.method === "POST") {
        const key = req.headers["idempotency-key"];
        const existing = state.byKey.get(key);
        if (existing) { settle(existing); return json(view(existing)); } // resume: no new job, no new reservation
        const kind = body.kind ?? "annotate";
        // Mirror the real API: discovery_id becomes the refund link and the
        // asset source; no files ride on the stored config.
        const config = body.discovery_id
          ? { kind, objects: body.objects, format: body.format, frames: body.frames,
              dedup: body.dedup ?? null, interval: body.interval ?? null,
              included_discovery_job: body.discovery_id, asset_job: body.discovery_id,
              discovery_refund_micro: DISCOVER_MICRO }
          : body;
        const job = { id: `job_${++state.seq}`, kind, state: "uploading",
          reserved: kind === "discover" ? DISCOVER_MICRO : ANNOTATE_MICRO,
          used: null, config, report: null };
        state.jobs.set(job.id, job); state.byKey.set(key, job);
        state.created[kind]++;
        state.reservations.push({ job: job.id, kind, amount: job.reserved });
        return json(view(job));
      }
      if (path === "/v1/jobs") {
        const job = state.byKey.get(url.searchParams.get("request_key"));
        if (job) settle(job);
        return json({ job: job ? view(job) : null });
      }
      const file = path.match(/^\/v1\/jobs\/(job_\w+)\/files\//);
      if (file && req.method === "PUT") {
        state.uploads[file[1]] = (state.uploads[file[1]] ?? 0) + 1;
        state.uploadBytes += data.length;
        return json({ part: 1, etag: "etag" });
      }
      const start = path.match(/^\/v1\/jobs\/(job_\w+)\/start$/);
      if (start) {
        const job = state.jobs.get(start[1]);
        if (job.state === "uploading") job.state = "queued";
        settle(job);
        return json(view(job));
      }
      const result = path.match(/^\/v1\/jobs\/(job_\w+)\/result(\/.*)?$/);
      if (result) return result[2]
        ? res.writeHead(200).end("{}")
        : json({ files: ["report.json", "preview.jpg", "annotations.json"] });
      const one = path.match(/^\/v1\/jobs\/(job_\w+)$/);
      if (one) {
        const job = state.jobs.get(one[1]);
        if (!job) return json({ error: { code: "not_found", message: "Unknown job." } }, 404);
        settle(job);
        return json(view(job));
      }
      return json({ error: { code: "not_found", message: "Unknown path." } }, 404);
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
  child.on("close", (code) => resolve({ code, stdout, stderr }));
});
const counters = () => ({
  created: { ...state.created }, uploads: { ...state.uploads },
  reservations: state.reservations.map((r) => `${r.kind}:${r.amount}`),
  captures: state.captures.map((c) => `${c.kind}:${c.amount}`),
  refunds: state.refunds.map((r) => r.amount),
});
const delivered = (output) => ["report.json", "preview.jpg", "annotations.json"]
  .every((f) => existsSync(join(home, output, f)));

test("interrupt on the discovery leg, re-run same command: chain completes, nothing duplicates", async () => {
  state = freshState(); // discovery held queued; annotate released once created
  state.release.annotate = true;
  const args = ["annotate", "a.jpg", "--objects", "auto", "--max-cost", "0.26", "--output", "resume-discover"];
  const first = await run(args, { SPYGLASS_WAIT_MINUTES: "0.01" });
  assert.equal(first.code, 5, first.stdout + first.stderr);
  const error = JSON.parse(first.stdout).error;
  assert.equal(error.code, "still_running");
  assert.match(error.message, /re-run the same annotate --objects auto command/);
  assert.match(error.message, /Do not download the discovery job/);
  assert.deepEqual(counters(), { created: { discover: 1, annotate: 0 }, uploads: { job_1: 1 },
    reservations: [`discover:${DISCOVER_MICRO}`], captures: [], refunds: [] });
  assert.equal(delivered("resume-discover"), false);

  state.release.discover = true; // the queued discovery now finishes server-side
  const second = await run(args);
  assert.equal(second.code, 0, second.stdout + second.stderr);
  const summary = JSON.parse(second.stdout);
  assert.deepEqual(summary.discovered_objects, ["cat"]);
  assert.equal(summary.cost_used_micro, ANNOTATE_MICRO);
  assert.equal(delivered("resume-discover"), true);
  // One job per kind, one upload in total: the annotate leg reuses the
  // discovery assets (discovery NOT re-uploaded on resume, annotate never
  // uploaded), one reservation + one capture per job, refund exactly once.
  assert.equal(state.jobs.get("job_2").config.asset_job, "job_1");
  assert.equal(state.jobs.get("job_2").config.files, undefined);
  assert.deepEqual(counters(), { created: { discover: 1, annotate: 1 },
    uploads: { job_1: 1 },
    reservations: [`discover:${DISCOVER_MICRO}`, `annotate:${ANNOTATE_MICRO}`],
    captures: [`discover:${DISCOVER_MICRO}`, `annotate:${ANNOTATE_MICRO}`],
    refunds: [DISCOVER_MICRO] });
});

test("interrupt on the annotate leg, re-run same command: resumes annotation, nothing duplicates", async () => {
  state = freshState(); // discovery completes at once; annotate held queued
  state.release.discover = true;
  const args = ["annotate", "a.jpg", "--objects", "auto", "--max-cost", "0.26", "--output", "resume-annotate"];
  const first = await run(args, { SPYGLASS_WAIT_MINUTES: "0.01" });
  assert.equal(first.code, 5, first.stdout + first.stderr);
  const error = JSON.parse(first.stdout).error;
  assert.equal(error.code, "still_running");
  assert.match(error.message, /re-run the same annotate command/);
  assert.deepEqual(counters(), { created: { discover: 1, annotate: 1 },
    uploads: { job_1: 1 },
    reservations: [`discover:${DISCOVER_MICRO}`, `annotate:${ANNOTATE_MICRO}`],
    captures: [`discover:${DISCOVER_MICRO}`], refunds: [] });
  assert.equal(delivered("resume-annotate"), false);

  state.release.annotate = true;
  const second = await run(args);
  assert.equal(second.code, 0, second.stdout + second.stderr);
  const summary = JSON.parse(second.stdout);
  assert.deepEqual(summary.discovered_objects, ["cat"]);
  assert.equal(summary.cost_used_micro, ANNOTATE_MICRO);
  assert.equal(delivered("resume-annotate"), true);
  // The re-run found the existing annotation by its auto key before any
  // discovery: no second discovery, no re-upload, refund exactly once.
  assert.deepEqual(counters(), { created: { discover: 1, annotate: 1 },
    uploads: { job_1: 1 },
    reservations: [`discover:${DISCOVER_MICRO}`, `annotate:${ANNOTATE_MICRO}`],
    captures: [`discover:${DISCOVER_MICRO}`, `annotate:${ANNOTATE_MICRO}`],
    refunds: [DISCOVER_MICRO] });
});
