import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import path from "node:path";
import test from "node:test";

// Guards for the ARD discovery manifest. The manifest is hand-written JSON
// served from public/.well-known/; these tests keep the two published paths
// identical and the entry findable (representative queries present, the
// identifier's publisher matching the host that serves the skill).

const root = path.join(import.meta.dirname, "..");
const read = (relative) => readFileSync(path.join(root, relative), "utf8");

test("ard.json and ai-catalog.json serve the same manifest", () => {
  assert.equal(
    read("public/.well-known/ard.json"),
    read("public/.well-known/ai-catalog.json"),
  );
});

test("the manifest entry is complete and honestly scoped", () => {
  const manifest = JSON.parse(read("public/.well-known/ard.json"));
  assert.equal(manifest.specVersion, "1.0");
  assert.equal(manifest.entries.length, 1);
  const [entry] = manifest.entries;
  assert.equal(entry.type, "application/agent-skills+md");
  assert.ok(entry.displayName.length > 0);
  // Private beta: discovery must not promise access the skill cannot grant.
  assert.match(entry.description, /invite only/i);
  const skillUrl = new URL(entry.url);
  assert.equal(skillUrl.pathname, "/skill.md");
  // The identifier's publisher segment is the host serving the manifest.
  assert.ok(
    entry.identifier.startsWith(`urn:air:${skillUrl.hostname}:`),
    `identifier ${entry.identifier} is not anchored to ${skillUrl.hostname}`,
  );
  // Without 2-5 representative queries a finder cannot rank the entry.
  assert.ok(entry.representativeQueries.length >= 2);
  assert.ok(entry.representativeQueries.length <= 5);
  for (const query of entry.representativeQueries) {
    assert.ok(query.trim().length > 0);
  }
});

test("robots.txt and headers advertise the manifest", () => {
  assert.match(
    read("public/robots.txt"),
    /^Agentmap: https:\/\/[^/]+\/\.well-known\/ard\.json$/m,
  );
  const config = read("next.config.ts");
  assert.match(config, /application\/ard\+json/);
  assert.match(config, /rel="ard"/);
});
