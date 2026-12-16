import assert from "node:assert/strict";
import test from "node:test";

import { SHAPES, createField, seeded } from "../src/components/tetris-field.ts";

const DESKTOP = { cols: 68, rows: 61, bottom: 58, left: 4, right: 57, top: 17, layers: 5, maxCells: 230, maxFalling: 3 };
const MOBILE = { cols: 47, rows: 77, bottom: 75, left: 3, right: 44, top: 5, layers: 4, maxCells: 110, maxFalling: 2 };
// Around 1280 px the page leaves a single column to the chart's right.
const NARROW = { cols: 62, rows: 61, bottom: 58, left: 4, right: 61, top: 17, layers: 5, maxCells: 230, maxFalling: 3 };

test("seven tetrominoes, each four joined cells in every rotation", () => {
  assert.equal(SHAPES.length, 7);
  for (const cells of SHAPES.flat()) {
    assert.equal(new Set(cells.map(String)).size, 4);
    const joined = [cells[0]];
    for (const [x, y] of joined) {
      for (const cell of cells) {
        if (!joined.includes(cell) && Math.abs(cell[0] - x) + Math.abs(cell[1] - y) === 1) joined.push(cell);
      }
    }
    assert.equal(joined.length, 4);
  }
});

for (const [name, layout] of [["desktop", DESKTOP], ["mobile", MOBILE]]) {
  test(`${name}: ten minutes of play clears and settles, stays bounded and off the chart`, () => {
    for (const seed of [1, 11, 42]) {
      const field = createField(layout, seeded(seed));
      let most = 0;
      for (let frame = 0; frame < 12000; frame++) {
        field.tick(0.05);
        if (frame % 20) continue;
        let cells = 0;
        field.owner.forEach((id, index) => {
          if (!id) return;
          cells++;
          assert.ok(!field.chart(index % layout.cols, Math.floor(index / layout.cols)), "a cell inside the chart");
        });
        most = Math.max(most, cells);
      }
      assert.ok(field.stats.clears > 10, `clears: ${field.stats.clears}`);
      assert.ok(field.stats.settles > 0, `settles: ${field.stats.settles}`);
      assert.ok(field.stats.landed > 200, `landed: ${field.stats.landed}`);
      // One burst removes at most a 7 by 5 patch, so the cap is soft by about that much.
      assert.ok(most <= layout.maxCells + 40, `cells: ${most}`);
    }
  });
}

test("the ragged edge never closes a gutter", () => {
  for (const layout of [DESKTOP, MOBILE, NARROW]) {
    for (let seed = 1; seed <= 10; seed++) {
      const field = createField(layout, seeded(seed));
      for (let y = layout.top + 1; y <= layout.bottom - 2; y++) {
        let first = -1;
        let last = -1;
        for (let x = 0; x < layout.cols; x++)
          if (field.chart(x, y)) {
            if (first < 0) first = x;
            last = x;
          }
        assert.ok(first >= Math.min(3, layout.left + 1), `left channel ${first} at row ${y}, seed ${seed}`);
        assert.ok(layout.cols - 1 - last >= Math.min(3, layout.cols - layout.right + 1), `right channel ${layout.cols - 1 - last} at row ${y}, seed ${seed}`);
      }
    }
  }
});

// Seeds that used to freeze for good (mobile 10: roof sealed below maxCells, so overgrowth
// never ran) or stall for minutes (mobile 83, narrow 3). Progress must never stop for long,
// and pieces must reach the corner below the chart's right side, which stayed empty when the
// ragged edge sealed the gutter.
for (const [name, layout, seed, seconds] of [
  ["mobile", MOBILE, 10, 1800],
  ["mobile", MOBILE, 83, 600],
  ["mobile", MOBILE, 11, 600],
  ["narrow", NARROW, 3, 900],
  ["narrow", NARROW, 11, 600],
]) {
  test(`${name} seed ${seed}: keeps progressing and fills below the chart`, () => {
    const field = createField(layout, seeded(seed));
    let last = 0;
    let landed = 0;
    let clears = 0;
    let gap = 0;
    const belowRight = new Set();
    for (let t = 0; t < seconds; t += 0.05) {
      field.tick(0.05);
      if (field.stats.landed !== landed || field.stats.clears !== clears) {
        gap = Math.max(gap, t - last);
        last = t;
        landed = field.stats.landed;
        clears = field.stats.clears;
      }
      if (Math.round(t / 0.05) % 20 === 0)
        field.owner.forEach((id, index) => {
          if (id && index % layout.cols >= layout.right - 1 && Math.floor(index / layout.cols) >= layout.bottom - 1) belowRight.add(index);
        });
    }
    assert.ok(Math.max(gap, seconds - last) < 30, `longest stall: ${Math.max(gap, seconds - last)}s`);
    assert.ok(belowRight.size > 0, "nothing ever landed below the chart's right side");
  });
}

test("chart rejects out-of-bounds coordinates", () => {
  const field = createField(DESKTOP, seeded(11));
  for (const [x, y] of [[-1, 20], [DESKTOP.cols, 20], [20, -1], [20, DESKTOP.rows]]) {
    assert.equal(field.chart(x, y), false);
  }
});
