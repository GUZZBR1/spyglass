import { spawn, spawnSync } from "node:child_process";
import { existsSync, readFileSync, writeFileSync, unlinkSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import { randomBytes } from "node:crypto";

const root = dirname(dirname(fileURLToPath(import.meta.url)));
const varsPath = join(root, ".dev.vars");
const hadVars = existsSync(varsPath);
const previousVars = hadVars ? readFileSync(varsPath) : null;
const secret = () => randomBytes(32).toString("hex");
const fixtureVars = [
  `ADMIN_SECRET=${secret()}`,
  `RUNNER_SECRET=${secret()}`,
  "RUNNER_URL=http://127.0.0.1:8788/",
  // Keep the integration test small while proving the same production rate-limiter path.
  "RESULT_FILE_RATE_LIMIT=3",
  "DEVICE_POLL_RATE_LIMIT=3",
  "DAILY_UNIT_CAP=2000",
  "MONTHLY_UNIT_CAP=20000",
].join("\n") + "\n";
let worker;

async function waitForWorker() {
  const until = Date.now() + 30_000;
  let lastError;
  while (Date.now() < until) {
    if (worker.exitCode !== null) throw new Error(`Wrangler exited before becoming ready (code ${worker.exitCode}).`);
    try {
      const response = await fetch("http://127.0.0.1:8787/");
      if (response.ok) return;
      lastError = new Error(`API health check returned ${response.status}`);
    } catch (error) {
      lastError = error;
    }
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  throw new Error(`Timed out waiting for Wrangler at http://127.0.0.1:8787/: ${lastError}`);
}

try {
  writeFileSync(varsPath, fixtureVars, { mode: 0o600 });
  const schema = spawnSync("npx", ["wrangler", "d1", "execute", "spyglass", "--local", "--file", "schema.sql"], {
    cwd: root, stdio: "inherit", shell: process.platform === "win32",
  });
  if (schema.status !== 0) throw new Error(`Could not initialize local D1 (exit ${schema.status}).`);

  worker = spawn(process.execPath, [join(root, "node_modules/wrangler/bin/wrangler.js"), "dev", "--ip", "127.0.0.1", "--port", "8787"], {
    cwd: root, stdio: "inherit",
  });
  await waitForWorker();
  const tests = spawnSync(process.execPath, ["--test", "test/api.test.mjs"], { cwd: root, stdio: "inherit" });
  if (tests.status !== 0) process.exitCode = tests.status ?? 1;
} catch (error) {
  console.error(error);
  process.exitCode = 1;
} finally {
  if (worker && worker.exitCode === null) {
    const stopped = new Promise((resolve) => worker.once("exit", resolve));
    worker.kill("SIGTERM");
    let timer;
    await Promise.race([stopped, new Promise((resolve) => { timer = setTimeout(resolve, 5000); })]);
    clearTimeout(timer);
    if (worker.exitCode === null) {
      const killed = new Promise((resolve) => worker.once("exit", resolve));
      worker.kill("SIGKILL");
      await killed;
    }
  }
  if (hadVars) writeFileSync(varsPath, previousVars, { mode: 0o600 });
  else if (existsSync(varsPath)) unlinkSync(varsPath);
}
