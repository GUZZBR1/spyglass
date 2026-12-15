import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import { transform } from "esbuild";

const source = await readFile(new URL("../src/pricing.ts", import.meta.url), "utf8");
const { code } = await transform(source, { loader: "ts", format: "esm" });
const { dollars, dollarsCeil, dollarsFloor } = await import(`data:text/javascript,${encodeURIComponent(code)}`);

test("amounts are shown in whole cents", () => {
  // micro, nearest, up, down
  for (const [micro, round, ceil, floor] of [
    [0, "$0.00", "$0.00", "$0.00"],
    [2_000, "<$0.01", "$0.01", "<$0.01"],
    [4_999, "<$0.01", "$0.01", "<$0.01"],
    [5_000, "$0.01", "$0.01", "<$0.01"],
    [83_334, "$0.08", "$0.09", "$0.08"],
    [250_000, "$0.25", "$0.25", "$0.25"],
    [333_334, "$0.33", "$0.34", "$0.33"],
    [20_000_000, "$20.00", "$20.00", "$20.00"],
    [-83_334, "-$0.08", "-$0.08", "-$0.09"],
    [-2_000, "$0.00", "$0.00", "-$0.01"],
  ]) assert.deepEqual([dollars(micro), dollarsCeil(micro), dollarsFloor(micro)], [round, ceil, floor], `${micro} micro`);
});

test("a short balance never reads as enough for the cost", () => {
  assert.equal(dollarsCeil(338_000), "$0.34");
  assert.equal(dollars(337_000), "$0.34"); // why the nearest cent is not used here
  assert.equal(dollarsFloor(337_000), "$0.33");
});
