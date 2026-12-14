import assert from "node:assert/strict";
import test from "node:test";

import { searchIndex } from "../src/lib/docs.ts";

// Same matching as DocsSearch (src/components/docs-search.tsx): a page is a
// result when the query appears in its title, a heading, or its indexed text.
function search(index, query) {
  const q = query.trim().toLowerCase();
  return index.filter(
    (entry) =>
      entry.title.toLowerCase().includes(q) ||
      entry.headings.some((heading) => heading.toLowerCase().includes(q)) ||
      entry.text.toLowerCase().includes(q),
  );
}

// Regression: the concept-batching methodology section pushed the SAM 3
// results table past the old 4,000-character index cap, so these terms —
// which appear only late in the benchmarks page — stopped finding it.
test("benchmarks page is findable by terms late in the page", () => {
  const index = searchIndex();
  for (const query of ["cgF1", "OWLv2"]) {
    const slugs = search(index, query).map((entry) => entry.slug);
    assert.ok(slugs.includes("benchmarks"), `searching "${query}" should find benchmarks, got: ${slugs}`);
  }
});
