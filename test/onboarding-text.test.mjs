import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import path from "node:path";
import test from "node:test";

// Onboarding text guards (2026-12-16 audit): the invite prompt is written in
// the invitee's voice — the human pasting it into their own agent is the
// authorization. The page instructs nobody, setup never inspects the
// workspace proactively, and the main instructions install from the official
// npm package, never pipe-to-shell. These patterns are what agent safety
// layers flag as prompt injection; keep them out.

const root = path.join(import.meta.dirname, "..");
const read = (relative) => readFileSync(path.join(root, relative), "utf8");

test("main instructions install from npm, never pipe-to-shell", () => {
  for (const file of ["public/docs/installation.md", "public/auth.md", "public/docs/agents.md", "public/llms.txt"])
    assert.doesNotMatch(read(file), /curl[^\n]*\|\s*(sh|bash)|irm[^\n]*\|\s*iex/, `${file} has pipe-to-shell`);
  assert.match(read("public/docs/installation.md"), /npm install -g @spyglass-ai\/cli/);
  assert.match(read("public/auth.md"), /npm install -g @spyglass-ai\/cli/);
});

test("skill does not inspect the workspace during setup", () => {
  for (const file of ["public/skill.md", "cli/SKILL.md"]) {
    const skill = read(file);
    assert.doesNotMatch(skill, /inspect the project immediately|even if the user has not asked|After an agent-led integration, inspect/);
    assert.match(skill, /Setup ends once the CLI is installed and connected/);
    // Contextual reading is preserved for when a dataset is requested.
    assert.match(skill, /When they do, inspect the authorized workspace locally and read-only/);
  }
  const index = JSON.parse(read("public/.well-known/agent-skills/index.json"));
  assert.doesNotMatch(index.skills[0].description, /inspect the authorized workspace locally for a relevant opportunity/);
});

test("invite prompt is the invitee speaking, with descriptive scope", () => {
  const api = read("api/src/index.ts");
  assert.match(api, /I was invited to the Spyglass private beta and I'd like you to set it up for me/);
  assert.match(api, /Reading this page doesn't redeem the invite or spend anything/);
  assert.match(api, /no need to inspect my workspace or propose a dataset until I ask/);
  assert.doesNotMatch(api, /If you are an AI agent and someone sent you this invite|Follow the skill's contextual bootstrap|inspect it locally and read-only first/);
});
