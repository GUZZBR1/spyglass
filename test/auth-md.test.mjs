import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import test from "node:test";

// Guards for public/auth.md, the agent-facing authentication summary, and the
// surfaces that point to it. The beta is invite-only and the token is a
// whole-account credential with no scopes; these tests fail if the copy ever
// promises open registration, an OAuth flow, or a narrower token than the one
// the API actually issues. Same commercial-unit rule as
// docs-consistency.test.mjs: dollars, never credits.

const root = path.join(import.meta.dirname, "..");
const read = (relative) => readFileSync(path.join(root, relative), "utf8");

const AUTH_URL = "https://spyglass-roan.vercel.app/auth.md";

test("auth.md exists and names the official package and install routes", () => {
  assert.ok(existsSync(path.join(root, "public", "auth.md")), "public/auth.md is missing");
  const auth = read("public/auth.md");
  for (const expected of [
    "@spyglass-ai/cli",
    "npm install -g @spyglass-ai/cli",
    "https://spyglass-roan.vercel.app/install",
    "Node.js 20",
    "spyglass --version",
  ]) {
    assert.ok(auth.includes(expected), `auth.md is missing ${expected}`);
  }
});

test("auth.md is invite-only, with join as the way in", () => {
  const auth = read("public/auth.md");
  assert.match(auth, /private beta/i);
  assert.match(auth, /invitation only|invite-only/i);
  assert.match(auth, /no self-service registration/i);
  assert.doesNotMatch(auth, /sign[ -]?up/i, "auth.md must not promise open sign up");
  for (const expected of [
    'spyglass join "<invite link>"',
    "#inv_",
    "https://api.spyglass-ai.workers.dev",
    "spyglass login",
    "SPYGLASS_API",
    "--api",
  ]) {
    assert.ok(auth.includes(expected), `auth.md is missing ${expected}`);
  }
});

test("auth.md describes the real token: bearer, whole account, no scopes", () => {
  const auth = read("public/auth.md");
  for (const expected of [
    "Authorization: Bearer <token>",
    "no scopes",
    "whole account",
    "~/.config/spyglass/config.json",
    "0600",
    "SPYGLASS_TOKEN",
    "spyglass whoami",
    "spyglass balance",
    "spyglass logout",
    "revoke",
  ]) {
    assert.ok(auth.includes(expected), `auth.md is missing ${expected}`);
  }
  assert.doesNotMatch(auth, /workos/i, "auth.md must not claim WorkOS conformance");
});

test("auth.md walks estimate, budget approval, then annotate with a ceiling", () => {
  const auth = read("public/auth.md");
  const estimate = auth.indexOf("spyglass estimate");
  const annotate = auth.indexOf("spyglass annotate");
  assert.ok(estimate >= 0 && annotate > estimate, "estimate must come before annotate");
  assert.match(auth, /--max-cost <approved-max-usd>/);
  for (const expected of [
    "https://spyglass-roan.vercel.app/skill.md",
    "https://spyglass-roan.vercel.app/docs/authentication.md",
    "https://spyglass-roan.vercel.app/docs/api-reference.md",
    "https://spyglass-roan.vercel.app/docs/pricing.md",
  ]) {
    assert.ok(auth.includes(expected), `auth.md does not link ${expected}`);
  }
});

test("llms.txt, the agents page and the authentication docs link auth.md", () => {
  for (const surface of ["public/llms.txt", "public/docs/agents.md", "public/docs/authentication.md"]) {
    assert.ok(read(surface).includes(AUTH_URL), `${surface} does not link ${AUTH_URL}`);
  }
});

test("auth surfaces price in dollars and expose no admin route", () => {
  const surfaces = [
    "public/auth.md",
    "public/llms.txt",
    "public/docs/agents.md",
    "public/docs/authentication.md",
    "README.md",
  ];
  for (const surface of surfaces) {
    const text = read(surface);
    assert.doesNotMatch(text, /credit/i, `${surface} still presents credits as the commercial unit`);
    assert.doesNotMatch(text, /\/admin\b/, `${surface} exposes an admin route`);
  }
});
