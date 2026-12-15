/** The progress bar: a strip three blocks tall that fills with the seven tetrominoes.
 *
 *  A block is 2 columns by 1 line, which is square on screen, and is drawn with the banner's half
 *  blocks, so a falling piece moves half a block at a time. A piece becomes part of the bar only when
 *  real progress covers it and every piece before it: the bar never shows more than was done. */

export type Piece = { type: string; cells: [row: number, column: number][] };

/** An exact 3x12 tiling using all seven shapes; one letter per piece. */
const SEGMENT = [
  "aaaacdeeefff",
  "bbcccddeghhf",
  "bbiiiidggghh",
];
const TYPES: Record<string, string> = { a: "I", b: "O", c: "L", d: "S", e: "T", f: "J", g: "T", h: "Z", i: "I" };
const MIRRORED: Record<string, string> = { L: "J", J: "L", S: "Z", Z: "S" };
export const BAR_ROWS = 3;
export const SKY_ROWS = 3;
export const SEGMENT_COLUMNS = SEGMENT[0].length;

/** Pieces in the order they land: left to right, never before what they rest on. */
export function pieces(segments: number): Piece[] {
  return Array.from({ length: segments }, (_, s) => {
    const byLetter = new Map<string, [number, number][]>();
    SEGMENT.forEach((line, row) => [...line].forEach((letter, x) => {
      const column = s * SEGMENT_COLUMNS + (s % 2 ? SEGMENT_COLUMNS - 1 - x : x);
      byLetter.set(letter, [...(byLetter.get(letter) ?? []), [row, column]]);
    }));
    const waiting = [...byLetter].map(([letter, cells]) => ({ type: s % 2 ? MIRRORED[TYPES[letter]] ?? TYPES[letter] : TYPES[letter], cells }));
    const filled = new Set<string>();
    const rests = (piece: Piece) => piece.cells.every(([row, column]) => row === BAR_ROWS - 1
      || filled.has(`${row + 1},${column}`) || piece.cells.some(([r, c]) => r === row + 1 && c === column));
    const left = (piece: Piece) => Math.min(...piece.cells.map(([, column]) => column));
    const ordered: Piece[] = [];
    while (waiting.length) {
      waiting.sort((a, b) => Number(rests(b)) - Number(rests(a)) || left(a) - left(b));
      const piece = waiting.shift()!;
      piece.cells.forEach(([row, column]) => filled.add(`${row},${column}`));
      ordered.push(piece);
    }
    return ordered;
  }).flat();
}

/** How many pieces real progress has paid for. */
export function earned(fraction: number, total: number): number {
  return Math.floor(Math.min(1, Math.max(0, fraction)) * total + 1e-9);
}

// Lilac shades around #818CF8, one per shape: [truecolor, 256 colors].
const SHADES: Record<string, [string, number]> = {
  I: ["129;140;248", 105], O: ["165;180;252", 147], T: ["139;124;246", 99], S: ["155;163;249", 111],
  Z: ["111;123;232", 69], J: ["95;106;212", 62], L: ["196;181;253", 183],
};
export type Level = 0 | 1 | 2;
export const ACCENT = SHADES.I;
export const color = (shade: [string, number], level: Level, background = false): string =>
  level === 0 ? "" : `\x1b[${background ? 48 : 38};${level === 2 ? `2;${shade[0]}` : `5;${shade[1]}`}m`;

/** The animation's memory between frames: how many pieces are in place and where the next one is. */
export type Board = { landed: number; drop: number; tick: number };
export const newBoard = (): Board => ({ landed: 0, drop: 0, tick: 0 });

const SKY_PIXELS = SKY_ROWS * 2;

/** The height of a piece above its slot, in half blocks, when it appears. */
const startHeight = (piece: Piece): number => SKY_PIXELS + Math.min(...piece.cells.map(([row]) => row)) * 2;
/** The lowest a piece can be drawn and still be wholly above the bar. */
const hoverHeight = (piece: Piece): number => Math.max(...piece.cells.map(([row]) => row)) * 2 + 2;

/** One frame later. `fraction` null means no total is known yet. */
export function step(board: Board, all: Piece[], fraction: number | null): Board {
  const paid = earned(fraction ?? 0, all.length);
  // Progress that arrived all at once lands at once; only the newest piece is seen falling.
  const landed = Math.max(Math.min(board.landed, paid), paid - 1);
  const next = all[landed];
  const drop = landed !== board.landed ? 0 : board.drop + 1;
  if (next && landed < paid && drop >= startHeight(next)) return { landed: landed + 1, drop: 0, tick: board.tick + 1 };
  // With nothing paid for, the piece falls through the sky only, and starts again from the top.
  return { landed, drop: next && landed === paid ? drop % SKY_PIXELS : drop, tick: board.tick + 1 };
}

/** The finished picture for a fraction: no falling piece. */
export const settled = (all: Piece[], fraction: number | null): Board =>
  ({ landed: earned(fraction ?? 0, all.length), drop: -1, tick: 0 });

/** The sky and the bar as terminal lines, `segments * 24` columns wide. */
export function draw(board: Board, segments: number, level: Level, fraction: number | null): string[] {
  const all = pieces(segments);
  const width = segments * SEGMENT_COLUMNS;
  const pixels: (string | null)[][] = Array.from({ length: SKY_PIXELS + BAR_ROWS * 2 }, () => Array(width).fill(null));
  const paint = (piece: Piece, lift: number) => piece.cells.forEach(([row, column]) => {
    for (const half of [0, 1]) {
      const y = SKY_PIXELS + row * 2 + half - lift;
      if (y >= 0 && y < pixels.length && !pixels[y][column]) pixels[y][column] = piece.type;
    }
  });
  all.slice(0, board.landed).forEach((piece) => paint(piece, 0));
  const next = all[board.landed];
  if (next && board.drop >= 0) {
    // While nothing is known, the sky shows one shape after another.
    const falling = fraction === null ? all[Math.floor(board.tick / SKY_PIXELS) % all.length] : next;
    paint(falling, board.landed < earned(fraction ?? 0, all.length)
      ? Math.max(0, startHeight(falling) - board.drop)
      : hoverHeight(falling) + SKY_PIXELS - 1 - board.drop % SKY_PIXELS);
  }

  return Array.from({ length: pixels.length / 2 }, (_, line) => {
    let out = "", open = "";
    const emit = (style: string, glyph: string) => {
      if (style !== open) { out += (open ? "\x1b[0m" : "") + style; open = style; }
      out += glyph;
    };
    for (let x = 0; x < width; x++) {
      const top = pixels[line * 2][x], bottom = pixels[line * 2 + 1][x];
      for (const half of [0, 1]) {
        if (top && bottom && top !== bottom && level) emit(color(SHADES[top], level) + color(SHADES[bottom], level, true), "▀");
        else if (top || bottom) emit(color(SHADES[(top ?? bottom)!], level), top && bottom ? "█" : top ? "▀" : "▄");
        // The empty part of the bar is a faint dot per block.
        else if (line >= SKY_ROWS && half === 0) emit(level ? "\x1b[2m" : "", "·");
        else emit("", " ");
      }
    }
    return out + (open ? "\x1b[0m" : "");
  });
}
