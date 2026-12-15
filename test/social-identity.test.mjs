import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import test from "node:test";

// Guards for the social card and the structured identity around it. The
// og:image is generated at build time by src/app/opengraph-image.tsx (no
// static social asset exists in the repo) and served from this domain;
// layout.tsx metadata must point at it with the real dimensions, and the
// Twitter card must be the large-image variant. The JSON-LD logo/image
// URLs must resolve to assets this repo actually serves: the logo mark
// (src/app/icon.svg) and the generated card. No invented entity facts:
// contact email stays out because it is env-driven (NEXT_PUBLIC_CONTACT_EMAIL
// in page.tsx), so hardcoding it here would drift from the published one.

const root = path.join(import.meta.dirname, "..");
const read = (relative) => readFileSync(path.join(root, relative), "utf8");

test("layout metadata advertises the generated 1200x630 social card", () => {
  const layout = read("src/app/layout.tsx");
  assert.ok(layout.includes('metadataBase: new URL("https://spyglass-roan.vercel.app")'));
  // Open Graph: coherent title/description plus the card with dimensions.
  assert.ok(layout.includes('title: "spyglass: let your agent see more"'));
  assert.ok(layout.includes(
    'images: [{ url: "/opengraph-image", width: 1200, height: 630, alt: "spyglass: turn any video into a labeled dataset" }]',
  ));
  // Twitter/X: large card, same image, same title/description as Open Graph.
  assert.ok(layout.includes('card: "summary_large_image"'));
  assert.ok(layout.includes('images: ["/opengraph-image"]'));
});

test("the card generator exports the advertised size, type and claim", () => {
  const card = read("src/app/opengraph-image.tsx");
  assert.ok(card.includes("export const size = { width: 1200, height: 630 };"));
  assert.ok(card.includes('export const contentType = "image/png";'));
  assert.ok(card.includes('export const alt = "spyglass: turn any video into a labeled dataset";'));
  // Landing identity and the real claim only: brand indigo, lilac mark,
  // hero headline, COCO/YOLO output, private beta. No metrics.
  for (const fact of ["#3F3DA1", "#AFA6FC", "spyglass", "Turn any video into a dataset.", "COCO and YOLO", "Private beta"]) {
    assert.ok(card.includes(fact), `social card is missing: ${fact}`);
  }
  assert.doesNotMatch(card, /\d+(\.\d+)?\s?%/, "social card must not carry unverified metrics");
});

test("JSON-LD logo and image point at assets this repo serves", () => {
  assert.ok(existsSync(path.join(root, "src/app/icon.svg")), "logo mark asset missing");
  assert.ok(existsSync(path.join(root, "src/app/opengraph-image.tsx")), "social card generator missing");
  const page = read("src/app/page.tsx");
  assert.ok(page.includes('logo: "https://spyglass-roan.vercel.app/icon.svg"'));
  assert.ok(page.includes('image: "https://spyglass-roan.vercel.app/opengraph-image"'));
  // Verified profiles only; no invented contact or entity details.
  assert.ok(page.includes('"https://github.com/santleme/spyglass"'));
  assert.ok(page.includes('"https://www.npmjs.com/package/@spyglass-ai/cli"'));
  assert.doesNotMatch(page, /"email":/, "JSON-LD must not hardcode the env-driven contact email");
});
