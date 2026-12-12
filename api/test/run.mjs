import { spawn, spawnSync } from "node:child_process";
import { mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import { randomBytes } from "node:crypto";

const root = dirname(dirname(fileURLToPath(import.meta.url)));
const secret = () => randomBytes(32).toString("hex");
const fixtureVars = {
  ADMIN_SECRET: secret(),
  RUNNER_SECRET: secret(),
  RUNNER_URL: "http://127.0.0.1:8788/",
  // Keep the integration test small while proving the same production rate-limiter path.
  RESULT_FILE_RATE_LIMIT: "3",
  DEVICE_POLL_RATE_LIMIT: "3",
  DAILY_UNIT_CAP: "2000",
  MONTHLY_UNIT_CAP: "20000",
};
const fixtureDir = await mkdtemp(join(tmpdir(), "spyglass-api-test-"));
const varsPath = join(fixtureDir, ".dev.vars");
await writeFile(varsPath, Object.entries(fixtureVars).map(([key, value]) => `${key}=${value}`).join("\n") + "\n", { mode: 0o600 });
let worker, testsProcess, signalExitCode;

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

function terminate(child) {
  if (child && child.exitCode === null) child.kill("SIGTERM");
}
const onSigint = () => { signalExitCode = 130; process.exitCode = 130; terminate(testsProcess); terminate(worker); };
const onSigterm = () => { signalExitCode = 143; process.exitCode = 143; terminate(testsProcess); terminate(worker); };
process.once("SIGINT", onSigint);
process.once("SIGTERM", onSigterm);

try {
  const schema = spawnSync("npx", ["wrangler", "d1", "execute", "spyglass", "--local", "--file", "schema.sql"], {
    cwd: root, stdio: "inherit", shell: process.platform === "win32",
  });
  if (schema.status !== 0) throw new Error(`Could not initialize local D1 (exit ${schema.status}).`);
  const columns = spawnSync("npx", ["wrangler", "d1", "execute", "spyglass", "--local", "--command", "PRAGMA table_info(users)", "--json"], {
    cwd: root, encoding: "utf8", shell: process.platform === "win32",
  });
  if (columns.status !== 0) throw new Error(`Could not inspect the local users table (exit ${columns.status}).`);
  const table = JSON.parse(columns.stdout);
  if (!table[0]?.results?.some((column) => column.name === "invite_ref")) {
    const migration = spawnSync("npx", ["wrangler", "d1", "execute", "spyglass", "--local", "--file", "migrations/0003_invite_revocation.sql"], {
      cwd: root, stdio: "inherit", shell: process.platform === "win32",
    });
    if (migration.status !== 0) throw new Error(`Could not apply the local invite-revocation migration (exit ${migration.status}).`);
  }

  worker = spawn(process.execPath, [
    join(root, "node_modules/wrangler/bin/wrangler.js"), "dev", "--ip", "127.0.0.1", "--port", "8787", "--env-file", varsPath,
  ], { cwd: root, stdio: "inherit" });
  await waitForWorker();

  testsProcess = spawn(process.execPath, ["--test", "test/api.test.mjs"], {
    cwd: root, stdio: "inherit", env: {
      ...process.env,
      TEST_ADMIN_SECRET: fixtureVars.ADMIN_SECRET,
      TEST_DEVICE_POLL_RATE_LIMIT: fixtureVars.DEVICE_POLL_RATE_LIMIT,
      TEST_RESULT_FILE_RATE_LIMIT: fixtureVars.RESULT_FILE_RATE_LIMIT,
    },
  });
  const code = await new Promise((resolve, reject) => {
    testsProcess.once("error", reject);
    testsProcess.once("exit", (status, signal) => resolve(status ?? (signal ? 1 : 0)));
  });
  if (code !== 0 && signalExitCode === undefined) process.exitCode = code;
} catch (error) {
  console.error(error);
  if (signalExitCode === undefined) process.exitCode = 1;
} finally {
  terminate(testsProcess);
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
  process.removeListener("SIGINT", onSigint);
  process.removeListener("SIGTERM", onSigterm);
  await rm(fixtureDir, { recursive: true, force: true });
}
