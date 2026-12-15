import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import path from "node:path";
import test from "node:test";

// Guards for the ARD discovery manifest. The manifest is hand-written JSON
// served from public/.well-known/; these tests keep the two published entry lists
// identical and the entry findable (representative queries present, the
// identifier's publisher matching the host that serves the skill).

const root = path.join(import.meta.dirname, "..");
const read = (relative) => readFileSync(path.join(root, relative), "utf8");

test("the v0.9 AI Catalog publishes the same entries as ARD", () => {
  const ard = JSON.parse(read("public/.well-known/ard.json"));
  const catalog = JSON.parse(read("public/.well-known/ai-catalog.json"));
  assert.equal(catalog.specVersion, "0.9");
  assert.deepEqual(catalog.entries, ard.entries);
  assert.deepEqual(catalog.host, ard.host);
});

test("the manifest entry is complete and honestly scoped", () => {
  const manifest = JSON.parse(read("public/.well-known/ard.json"));
  assert.equal(manifest.entries.length, 1);
  const [entry] = manifest.entries;
  assert.equal(entry.type, "application/agent-skills+md");
  assert.ok(entry.displayName.length > 0);
  // Private beta: discovery must not promise access the skill cannot grant.
  assert.match(entry.description, /invite only/i);
  const skillUrl = new URL(entry.url);
  assert.equal(skillUrl.protocol, "https:");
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

test("robots.txt advertises the manifest on the publisher origin", () => {
  const { host, entries: [entry] } = JSON.parse(read("public/.well-known/ard.json"));
  const skillUrl = new URL(entry.url);
  assert.equal(host.identifier, skillUrl.hostname);
  assert.ok(read("public/robots.txt").split(/\r?\n/).includes(
    `Agentmap: ${new URL("/.well-known/ard.json", skillUrl).href}`,
  ));
});
