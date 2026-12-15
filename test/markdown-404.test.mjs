import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import path from "node:path";
import test from "node:test";
import {
  DOC_SLUGS,
  MARKDOWN_404_BODY,
  MARKDOWN_ACCEPT_PATTERN,
  REDIRECTED_DOC_SLUGS,
  isKnownDocsPath,
  markdown404Response,
  wantsMarkdown,
} from "../src/lib/markdown-404.mjs";
import { API_NOT_FOUND_BODY, apiNotFoundResponse } from "../src/lib/api-not-found.mjs";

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

// One negotiation rule, three mechanisms: the parser, the rewrite pattern
// and the proxy matcher literal must agree on every header below. q=0 is a
// refusal and must never receive Markdown; media types are case-insensitive.
const NEGOTIATION = [
  ["text/markdown", true],
  ["TEXT/MARKDOWN", true],
  ["Text/Markdown;q=0.9", true],
  ["text/html, text/markdown;q=0.9", true],
  ["text/markdown, text/html", true],
  ["text/markdown;q=0.001", true],
  ["text/markdown;charset=utf-8", true],
  ["text/markdown;q=0", false],
  ["text/markdown; q=0.0", false],
  ["text/markdown;q=0.000", false],
  ["text/markdown ; q = 0", false],
  ["text/markdown;charset=utf-8;q=0", false],
  ["text/html, text/markdown;q=0, */*;q=0.8", false],
  ["text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8", false],
  ["text/html", false],
  ["*/*", false],
  ["text/markdown2", false],
  ["xtext/markdown", false],
  ["application/json", false],
  ["", false],
];

test("markdown negotiation honours q-values and case", () => {
  for (const [accept, expected] of NEGOTIATION) {
    assert.equal(wantsMarkdown(accept), expected, `wantsMarkdown(${JSON.stringify(accept)})`);
  }
  assert.equal(wantsMarkdown(null), false);
  assert.equal(wantsMarkdown(undefined), false);
});

test("the rewrite pattern negotiates exactly like the parser", () => {
  // Next anchors has-header regexes; test the anchored form it compiles.
  const pattern = new RegExp(`^${MARKDOWN_ACCEPT_PATTERN}$`);
  for (const [accept, expected] of NEGOTIATION) {
    assert.equal(pattern.test(accept), expected, `pattern vs ${JSON.stringify(accept)}`);
  }
});

test("the 404 body is Markdown with the agent entry points", async () => {
  for (const link of ["](/llms.txt)", "](/skill.md)", "](/auth.md)", "](/docs)", "](/)"]) {
    assert.ok(MARKDOWN_404_BODY.includes(link), `missing link ${link}`);
  }
  const response = markdown404Response();
  assert.equal(response.status, 404);
  assert.equal(response.headers.get("content-type"), "text/markdown; charset=utf-8");
  assert.equal(response.headers.get("vary"), "Accept");
  assert.equal(response.headers.get("cache-control"), "no-store");
  assert.equal(await response.text(), MARKDOWN_404_BODY);
});

test("the fallback rewrite and the docs proxy are wired for Markdown only", () => {
  const config = read("next.config.ts");
  assert.match(config, /fallback: \[\{ source: "\/:path\*", has: markdown, destination: "\/not-found\.md" \}\]/);
  assert.match(config, /value: MARKDOWN_ACCEPT_PATTERN/);
  const proxy = read("src/proxy.ts");
  assert.match(proxy, /source: "\/docs\/:path\*"/);
  // The matcher value is a literal copy of the pattern (matcher values must
  // be statically analyzable); it must not drift from the shared pattern.
  const literal = proxy.match(/key: "accept",\s*value:\s*"((?:[^"\\]|\\.)*)"/);
  assert.ok(literal, "proxy matcher accept value not found");
  assert.equal(JSON.parse(`"${literal[1]}"`), MARKDOWN_ACCEPT_PATTERN);
});

test("/api and /api/* answer a structured JSON 404 pointing at the real API", async () => {
  const response = apiNotFoundResponse();
  assert.equal(response.status, 404);
  assert.equal(response.headers.get("content-type")?.split(";")[0], "application/json");
  assert.equal(response.headers.get("cache-control"), "no-store");
  const body = await response.json();
  assert.deepEqual(body, API_NOT_FOUND_BODY);
  assert.equal(body.error.code, "not_found");
  assert.ok(
    body.error.message.includes("https://api.spyglass-ai.workers.dev"),
    "message must carry the absolute API URL",
  );
  // Both the bare path and the catch-all delegate to the shared response,
  // so neither can drift to another status or body.
  for (const route of ["src/app/api/route.ts", "src/app/api/[...path]/route.ts"]) {
    const source = read(route);
    assert.match(source, /apiNotFoundResponse\(\)/, route);
    assert.doesNotMatch(source, /status:/, `${route} must not set its own status`);
  }
});

test("/privacy redirects to the privacy page", () => {
  const config = read("next.config.ts");
  assert.match(config, /\{ source: "\/privacy", destination: "\/docs\/privacy", permanent: false \}/);
});

test("the privacy page states facts and invents no contact", () => {
  const privacy = read("public/docs/privacy.md");
  for (const fact of [
    // The home page publishes a beta contact email; the request collects
    // name, organization and intended use (src/app/page.tsx).
    "publishes a contact email for beta access",
    "your name, your organization and what you want to annotate",
    // Material subprocessors confirmed in the code: Cloudflare Workers/D1/R2
    // plus Workers AI Clef-2 over sampled discovery frames
    // (api/wrangler.toml, api/src/verify.js), Modal engine, Vercel site,
    // Resend invite email when configured.
    "Cloudflare hosts the API (Workers), the database (D1) and private file storage (R2)",
    "Clef-2 on Cloudflare Workers AI",
    "sampled frames",
    "Modal runs the GPU engine",
    "SAM 3",
    "Vercel hosts this website",
    "Resend sends the invite email when email delivery is configured",
    "not human reviewed",
    "not used to train models",
    // Retention, qualified: timeout/no-report inputs wait for the sweep,
    // and the tombstone keeps more than key + final state.
    "If a job times out or stops reporting",
    "about 24 hours",
    "job and account ids, the idempotency key, the final state, the reserved and used amounts, the error message",
    "billing ledger is retained",
    "rate-limit counters are keyed by account id or IP address",
    "spyglass_admin",
    "SHA-256 hash of your token, not the token itself",
    "~/.config/spyglass/config.json",
    "by invitation",
  ]) {
    assert.ok(privacy.includes(fact), `privacy page is missing: ${fact}`);
  }
  // Claims the code contradicts must not come back.
  assert.doesNotMatch(privacy, /[Nn]o contact email is published/);
  assert.doesNotMatch(privacy, /Inputs are deleted after processing\./);
  assert.doesNotMatch(privacy, /[\w.+-]+@[\w-]+\.[\w.]+/, "privacy page must not publish an invented email");
  for (const link of ["](/docs/concepts)", "](/docs/faq)", "](/docs/authentication)", "](/auth.md)", "](/)"]) {
    assert.ok(privacy.includes(link), `privacy page is missing link ${link}`);
  }
});
