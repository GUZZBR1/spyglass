/**
 * Numbers built from interlocking blocks. Each glyph is a matrix of equal squares, cut into pieces
 * of up to four: a paler joint ties the squares of one piece, and a clear gap separates the pieces.
 *
 * Decorative only. The caller provides the real value to screen readers.
 */
const LARGE: Record<string, string> = {
  "0": "01110 11011 11011 11011 11011 11011 01110",
  "1": "00110 01110 00110 00110 00110 00110 11111",
  "2": "11110 00011 00011 01110 11000 11000 11111",
  "3": "11110 00011 00011 01110 00011 00011 11110",
  "4": "00011 00111 01111 11011 11111 00011 00011",
  "5": "11111 11000 11110 00011 00011 11011 01110",
  "6": "01110 11000 11000 11110 11011 11011 01110",
  "7": "11111 00011 00011 00110 01100 01100 01100",
  "8": "01110 11011 11011 01110 11011 11011 01110",
  "9": "01110 11011 11011 01111 00011 00011 01110",
  "%": "11001 11010 00010 00100 01000 01011 10011",
  ".": "00 00 00 00 00 11 11",
  "−": "0000 0000 0000 1111 0000 0000 0000",
  "+": "00000 00100 00100 11111 00100 00100 00000",
  p: "0000 0000 1110 1011 1110 1000 1000",
};

/** 3x5, for the smaller sizes, where five columns would not survive. */
const SMALL: Record<string, string> = {
  "0": "111 101 101 101 111",
  "1": "010 110 010 010 111",
  "2": "111 001 111 100 111",
  "3": "111 001 111 001 111",
  "4": "101 101 111 001 001",
  "5": "111 100 111 001 111",
  "6": "111 100 111 101 111",
  "7": "111 001 001 001 001",
  "8": "111 101 111 101 111",
  "9": "111 101 111 001 111",
  "%": "101 001 010 100 101",
  ".": "0 0 0 0 1",
  "+": "000 010 111 010 000",
  "×": "000 101 010 101 000",
  "−": "000 000 111 000 000",
  p: "000 110 101 110 100",
};

type Cell = readonly [x: number, y: number, piece: number];

/** Cuts a glyph into connected pieces, always the same way: first free cell in reading order. */
function cut(bitmap: string): { width: number; cells: Cell[] } {
  const rows = bitmap.split(" ");
  const free = new Set<string>();
  rows.forEach((row, y) => [...row].forEach((on, x) => on === "1" && free.add(`${x},${y}`)));
  const cells: Cell[] = [];
  let piece = 0;
  for (const start of [...free]) {
    if (!free.delete(start)) continue;
    const members = [start.split(",").map(Number)];
    for (let i = 0; i < members.length && members.length < 4; i++) {
      const [x, y] = members[i];
      for (const [nx, ny] of [[x + 1, y], [x, y + 1], [x - 1, y]]) {
        if (members.length < 4 && free.delete(`${nx},${ny}`)) members.push([nx, ny]);
      }
    }
    for (const [x, y] of members) cells.push([x, y, piece]);
    piece++;
  }
  return { width: rows[0].length, cells };
}

const cutAll = (font: Record<string, string>) =>
  Object.fromEntries(Object.entries(font).map(([char, bitmap]) => [char, cut(bitmap)]));

const FONTS = {
  large: { glyphs: cutAll(LARGE), rows: 7, height: 0.72, gap: 0.14, joint: 0.45 },
  medium: { glyphs: cutAll(SMALL), rows: 5, height: 0.72, gap: 0.12, joint: 0.45 },
  // At a few pixels per cell a joint would only blur the digit.
  small: { glyphs: cutAll(SMALL), rows: 5, height: 1.07, gap: 0.1, joint: 0 },
};

export function BlockNumber({ value, size = "large" }: { value: string; size?: keyof typeof FONTS }) {
  const { glyphs, rows, height, gap, joint } = FONTS[size];
  const rects: React.ReactNode[] = [];
  let left = 0;
  [...value].forEach((char, i) => {
    const glyph = glyphs[char];
    if (!glyph) return;
    for (const [x, y, piece] of glyph.cells) {
      const joined = (dx: number, dy: number) => glyph.cells.some(([cx, cy, p]) => p === piece && cx === x + dx && cy === y + dy);
      const at = { x: left + x + gap / 2, y: y + gap / 2 };
      const side = 1 - gap;
      const key = `${i}-${x}-${y}`;
      rects.push(<rect key={key} {...at} width={side} height={side} />);
      if (joint && joined(1, 0)) rects.push(<rect key={`${key}-r`} x={at.x + side} y={at.y} width={gap} height={side} opacity={joint} />);
      if (joint && joined(0, 1)) rects.push(<rect key={`${key}-b`} x={at.x} y={at.y + side} width={side} height={gap} opacity={joint} />);
    }
    left += glyph.width + 1;
  });
  const width = Math.max(1, left - 1);
  return (
    <svg className="block-number" viewBox={`0 0 ${width} ${rows}`} style={{ width: `${(width / rows) * height}em`, height: `${height}em` }} fill="currentColor" aria-hidden="true">
      {rects}
    </svg>
  );
}
