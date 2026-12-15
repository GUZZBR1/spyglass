import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import path from "node:path";
import test from "node:test";
import {
  DOC_SLUGS,
  MARKDOWN_404_BODY,
  REDIRECTED_DOC_SLUGS,
  isKnownDocsPath,
  markdown404Response,
  wantsMarkdown,
} from "../src/lib/markdown-404.mjs";

// Contract for the Markdown 404 and the factual privacy page, without a
// build. The HTTP behaviour against the production build is covered by
// test/markdown-404.http.mjs.

const root = path.join(import.meta.dirname, "..");
const read = (relative) => readFileSync(path.join(root, relative), "utf8");

test("the proxy slug mirror matches the sidebar list, privacy included", () => {
  const sidebar = [...read("src/lib/docs.ts").matchAll(/\{ slug: "([^"]+)", group: "[^"]+" \}/g)].map((match) => match[1]);
  assert.deepEqual(DOC_SLUGS, sidebar);
  assert.ok(DOC_SLUGS.includes("privacy"));
});

test("the redirect mirror matches next.config.ts and privacy is a page now", () => {
  const moved = [...read("next.config.ts").matchAll(/\["([^"]+)", "([^"]+)"\]/g)];
  assert.deepEqual(REDIRECTED_DOC_SLUGS, moved.map((match) => match[1]));
  assert.ok(!REDIRECTED_DOC_SLUGS.includes("privacy"), "/docs/privacy must serve the page, not redirect");
});

test("known docs paths pass through, unknown ones get the Markdown 404", () => {
  for (const known of [
    "/docs",
    "/docs/quickstart",
    "/docs/quickstart.md",
    "/docs/quickstart/",
    "/docs/use-cases/ai-agents",
    "/docs/use-cases/ai-agents.md",
    "/docs/privacy",
    "/docs/privacy.md",
    "/docs/commands",
    "/docs/commands.md",
  ]) {
    assert.equal(isKnownDocsPath(known), true, known);
  }
  for (const unknown of [
    "/docs/inexistente",
    "/docs/inexistente.md",
    "/docs/use-cases/nope",
    "/docs/QUICKSTART",
    "/docs/quickstart/extra",
    "/docs/quickstart.html",
    "/nao-existe",
  ]) {
    assert.equal(isKnownDocsPath(unknown), false, unknown);
  }
});

test("markdown negotiation follows the existing rewrite rule", () => {
  assert.equal(wantsMarkdown("text/markdown"), true);
  assert.equal(wantsMarkdown("text/html, text/markdown;q=0.9"), true);
  assert.equal(wantsMarkdown("text/html"), false);
  assert.equal(wantsMarkdown("*/*"), false);
  assert.equal(wantsMarkdown(null), false);
  assert.equal(wantsMarkdown(undefined), false);
});

test("the 404 body is Markdown with the agent entry points", async () => {
  for (const link of ["](/llms.txt)", "](/skill.md)", "](/auth.md)", "](/docs)", "](/)"]) {
    assert.ok(MARKDOWN_404_BODY.includes(link), `missing link ${link}`);
  }
  const response = markdown404Response();
  assert.equal(response.status, 404);
  assert.equal(response.headers.get("content-type"), "text/markdown; charset=utf-8");
  assert.equal(await response.text(), MARKDOWN_404_BODY);
});

test("the fallback rewrite and the docs proxy are wired for Markdown only", () => {
  const config = read("next.config.ts");
  assert.match(config, /fallback: \[\{ source: "\/:path\*", has: markdown, destination: "\/not-found\.md" \}\]/);
  const proxy = read("src/proxy.ts");
  assert.match(proxy, /source: "\/docs\/:path\*"/);
  assert.match(proxy, /key: "accept", value: "\.\*text\/markdown\.\*"/);
});

test("the privacy page states facts and invents no contact", () => {
  const privacy = read("public/docs/privacy.md");
  for (const fact of [
    "private storage",
    "Modal",
    "SAM 3",
    "not human reviewed",
    "not used to train models",
    "deleted after processing",
    "about 24 hours",
    "billing ledger is retained",
    "SHA-256 hash of your token, not the token itself",
    "~/.config/spyglass/config.json",
    "by invitation",
  ]) {
    assert.ok(privacy.includes(fact), `privacy page is missing: ${fact}`);
  }
  assert.doesNotMatch(privacy, /[\w.+-]+@[\w-]+\.[\w.]+/, "privacy page must not publish an invented email");
  for (const link of ["](/docs/concepts)", "](/docs/faq)", "](/docs/authentication)", "](/auth.md)", "](/)"]) {
    assert.ok(privacy.includes(link), `privacy page is missing link ${link}`);
  }
});
