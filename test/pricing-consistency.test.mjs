import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import path from "node:path";
import test from "node:test";

// Anti-drift guard for prices: api/src/pricing.ts is the single source of
// truth (the server returns it from /v1/balance and /v1/estimates), and the
// two readable copies — /pricing.md for agents and /docs/pricing for humans —
// must state the same numbers. Changing a price in pricing.ts without
// updating both pages fails here, and so does editing a page to a wrong
// price. The semantic rules that used to diverge between surfaces (empty
// discovery is free, cancelling always costs $0) are guarded too.

const root = path.join(import.meta.dirname, "..");
const read = (relative) => readFileSync(path.join(root, relative), "utf8");
// Docs wrap lines mid-phrase; compare on collapsed whitespace.
const flat = (relative) => read(relative).replace(/\s+/g, " ");

function pricingConstants() {
  const source = read("api/src/pricing.ts");
  const constant = (name) => {
    const match = source.match(new RegExp(`${name}:\\s*([0-9][0-9_.]*)`));
    assert.ok(match, `api/src/pricing.ts no longer defines ${name}`);
    return Number(match[1].replaceAll("_", ""));
  };
  return {
    perHour: constant("video_usd_per_hour_at_1fps"),
    perMinute: constant("video_usd_per_minute_at_1fps"),
    per1000Images: constant("image_usd_per_1000"),
    imageMicro: constant("image_micro"),
    discoverMicro: constant("discover_standalone_micro"),
    includedFrames: constant("discover_included_max_frames"),
    grantMicro: constant("beta_grant_micro"),
  };
}

const dollars = (value) => `$${value.toFixed(2)}`;
const micro = (value) => value.toLocaleString("en-US");

test("pricing pages state the prices from api/src/pricing.ts", () => {
  const price = pricingConstants();
  const expected = [
    `${dollars(price.perMinute)} per minute`,
    `${dollars(price.perHour)} per hour`,
    `${dollars(price.per1000Images)} per 1,000`,
    dollars(price.grantMicro / 1_000_000),
    dollars(price.discoverMicro / 1_000_000),
    `${price.includedFrames} sampled frames`,
    // Standalone discovery is free when it finds nothing.
    "$0 when it finds nothing",
    // Cancelling costs $0 in any state; the reservation is released.
    /[Cc]ancelling a job costs \$0 in any state/,
  ];
  for (const page of ["public/pricing.md", "public/docs/pricing.md"]) {
    const text = flat(page);
    for (const phrase of expected) {
      const found = phrase instanceof RegExp ? phrase.test(text) : text.includes(phrase);
      assert.ok(found, `${page} is missing ${phrase} (from api/src/pricing.ts)`);
    }
  }
});

test("machine-readable pricing carries the microdollar amounts", () => {
  const price = pricingConstants();
  const text = flat("public/pricing.md");
  for (const amount of [price.imageMicro, price.discoverMicro, price.grantMicro]) {
    assert.ok(text.includes(micro(amount)), `public/pricing.md is missing ${micro(amount)} microdollars`);
  }
  assert.doesNotMatch(text, /credit/i, "public/pricing.md presents credits as the commercial unit");
  // Served as markdown, like the other root .md files.
  assert.match(read("next.config.ts"), /:file\([^)]*\bpricing\b[^)]*\)\.md/, "next.config.ts does not serve /pricing.md as text/markdown");
});

test("no docs surface contradicts empty-discovery or cancel pricing", () => {
  const docsDir = path.join(root, "public", "docs");
  const pages = readdirSync(docsDir, { recursive: true })
    .filter((name) => name.endsWith(".md"))
    .map((name) => `public/docs/${name}`);
  for (const page of pages) {
    const text = flat(page);
    assert.doesNotMatch(
      text,
      /charged once queued|queued is charged|from here on is charged|free while (it is )?uploading/i,
      `${page} still says cancelling after queueing is charged; cancelling always costs $0`,
    );
  }
  // The surfaces that state the standalone discovery price must state the
  // empty-is-free exception with it.
  for (const page of ["public/docs/cli-reference.md", "public/docs/object-discovery.md"]) {
    assert.match(flat(page), /\$0 (if|when) it finds nothing/, `${page} states the $0.25 discovery price without the empty-is-free exception`);
  }
});
