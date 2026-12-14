import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, mkdirSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

const script = fileURLToPath(new URL("../scripts/deploy-changes.sh", import.meta.url));

test("an API push replacing a queued engine deploy still deploys the engine", () => {
  const dir = mkdtempSync(join(tmpdir(), "deploy-changes-"));
  const git = (...args) => execFileSync("git", args, { cwd: dir, encoding: "utf8" }).trim();
  git("init", "-q"); git("config", "user.email", "t@t"); git("config", "user.name", "t");
  mkdirSync(join(dir, "api")); mkdirSync(join(dir, "engine"));
  writeFileSync(join(dir, "api/x"), "a"); writeFileSync(join(dir, "engine/x"), "e");
  git("add", "-A"); git("commit", "-qm", "base");
  const base = git("rev-parse", "HEAD");
  writeFileSync(join(dir, "engine/x"), "e2"); git("commit", "-qam", "engine");
  const enginePush = git("rev-parse", "HEAD");
  writeFileSync(join(dir, "api/x"), "a2"); git("commit", "-qam", "api");
  // API last deployed at the engine push; engine last deployed at base,
  // because its queued run was replaced by the API push.
  const out = execFileSync("sh", [script, enginePush, base], { cwd: dir, encoding: "utf8" });
  assert.match(out, /^api=true/m);
  assert.match(out, /^engine=true/m, "engine change must not be stranded");
  const current = execFileSync("sh", [script, git("rev-parse", "HEAD"), git("rev-parse", "HEAD")],
    { cwd: dir, encoding: "utf8" });
  assert.match(current, /^api=false/m);
  assert.match(current, /^engine=false/m);
  const unknown = execFileSync("sh", [script, "unknown", "unknown"], { cwd: dir, encoding: "utf8" });
  assert.match(unknown, /^api=true/m);
  assert.match(unknown, /^engine=true/m);
});

test("a partial engine deploy after the last success makes the reference unknown", async () => {
  const { execFileSync } = await import("node:child_process");
  const code = `
import importlib.util, sys
spec = importlib.util.spec_from_file_location("prev", "scripts/deploy-prev.py")
prev = importlib.util.module_from_spec(spec); spec.loader.exec_module(prev)
api, engine = "Deploy API to Cloudflare", "Deploy engine to Modal"
# Newest first: revert run skipped engine, before it a partial failure
# (runner published, discover failed), before that the last full success.
runs = [
  {"head_sha": "revert", "jobs": {api: "success", engine: "skipped"}},
  {"head_sha": "partial", "jobs": {api: "skipped", engine: "failure"}},
  {"head_sha": "good", "jobs": {api: "success", engine: "success"}},
]
result = prev.decide([api, engine], runs)
assert result == ["revert", "unknown"], result
# No failure since success: reference stands.
runs[1]["jobs"][engine] = "skipped"
assert prev.decide([api, engine], runs) == ["revert", "good"]
print("ok")`;
  const out = execFileSync("python3", ["-c", code], { encoding: "utf8" });
  assert.match(out, /ok/);
});
