// Creates or upgrades the local D1 database. schema.sql does not add columns to a table that already exists.
import { spawnSync } from "node:child_process";
import { dirname } from "node:path";
import { fileURLToPath } from "node:url";

const root = dirname(dirname(fileURLToPath(import.meta.url)));
const d1 = (...args) => {
  const run = spawnSync("npx", ["wrangler", "d1", "execute", "spyglass", "--local", ...args], {
    cwd: root, encoding: "utf8", shell: process.platform === "win32",
  });
  if (run.status !== 0) throw new Error(`Local D1 command failed: ${run.stderr || run.stdout}`);
  return run.stdout;
};

d1("--file", "schema.sql");
const columns = JSON.parse(d1("--command", "PRAGMA table_info(users)", "--json"));
if (!columns[0]?.results?.some((column) => column.name === "invite_ref")) d1("--file", "migrations/0003_invite_revocation.sql");
