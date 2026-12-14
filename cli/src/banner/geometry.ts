/** The logo's S tetromino, drawn with half blocks.
 *
 *  A terminal cell is about twice as tall as it is wide, so half a cell is roughly a square pixel.
 *  On that pixel grid each tile is 3x3 and neighbours are 1 pixel apart, sideways and vertically.
 *  A tile between 2x2 and 3x3 would need glyphs partial in both directions at once, which the Block
 *  Elements do not offer beyond quadrants. */
export const MARK = [
  [0, 1, 1],
  [1, 1, 0],
] as const;

const TILE = 3;
const GAP = 1;

/** The mark as rows of on/off pixels. */
export function bitmap(): boolean[][] {
  const step = TILE + GAP;
  const width = MARK[0].length * step - GAP;
  const height = MARK.length * step - GAP;
  return Array.from({ length: height }, (_, y) => Array.from({ length: width }, (_, x) =>
    y % step < TILE && x % step < TILE && MARK[Math.floor(y / step)][Math.floor(x / step)] === 1));
}

/** Two pixel rows make one terminal line. All lines have the same width. */
export function glyphs(pixels = bitmap()): string[] {
  return Array.from({ length: Math.ceil(pixels.length / 2) }, (_, line) => pixels[line * 2]
    .map((top, x) => {
      const bottom = pixels[line * 2 + 1]?.[x] ?? false;
      return top ? (bottom ? "█" : "▀") : bottom ? "▄" : " ";
    }).join(""));
}
