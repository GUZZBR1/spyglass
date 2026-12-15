import assert from "node:assert/strict";
import test from "node:test";

import { SHAPES, createField, seeded } from "../src/components/tetris-field.ts";

const DESKTOP = { cols: 68, rows: 61, bottom: 58, left: 4, right: 57, top: 17, layers: 5, maxCells: 230, maxFalling: 3 };
const MOBILE = { cols: 47, rows: 77, bottom: 75, left: 3, right: 44, top: 5, layers: 4, maxCells: 110, maxFalling: 2 };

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

test("chart rejects out-of-bounds coordinates", () => {
  const field = createField(DESKTOP, seeded(11));
  for (const [x, y] of [[-1, 20], [DESKTOP.cols, 20], [20, -1], [20, DESKTOP.rows]]) {
    assert.equal(field.chart(x, y), false);
  }
});
