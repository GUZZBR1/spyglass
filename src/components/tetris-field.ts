/**
 * A game of Tetris nobody is playing, around a solid obstacle. Pieces fall, land, clear runs of
 * cells and settle into the holes. Pure state on a grid, in cell units: no DOM, no drawing.
 *
 * The obstacle is the chart. Its roof is a surface to stack on, the gutters beside it run down to a
 * floor level with its lower edge, and no cell ever goes deeper into it than one cell of padding.
 */
export type Layout = {
  cols: number;
  /** The floor. */
  rows: number;
  /** The chart's columns are [left, right), and its roof is at row `top`. */
  left: number;
  right: number;
  top: number;
  /** How many layers may pile on the roof before that spot breaks up. */
  layers: number;
  maxCells: number;
  maxFalling: number;
};

type Cell = readonly [number, number];

const BASES: Record<string, Cell[]> = {
  I: [[0, 0], [1, 0], [2, 0], [3, 0]],
  O: [[0, 0], [1, 0], [0, 1], [1, 1]],
  T: [[0, 0], [1, 0], [2, 0], [1, 1]],
  S: [[1, 0], [2, 0], [0, 1], [1, 1]],
  Z: [[0, 0], [1, 0], [1, 1], [2, 1]],
  J: [[0, 0], [0, 1], [1, 1], [2, 1]],
  L: [[2, 0], [0, 1], [1, 1], [2, 1]],
};

/** A quarter turn clockwise, pushed back to the origin. */
function turn(cells: Cell[]): Cell[] {
  const turned = cells.map(([x, y]) => [-y, x] as const);
  const left = Math.min(...turned.map(([x]) => x));
  const top = Math.min(...turned.map(([, y]) => y));
  return turned.map(([x, y]) => [x - left, y - top] as const);
}

/** Every tetromino in its four rotations. */
export const SHAPES: Cell[][][] = Object.values(BASES).map((base) => {
  const turns = [base];
  while (turns.length < 4) turns.push(turn(turns[turns.length - 1]));
  return turns;
});

export type Falling = {
  id: number;
  shape: number;
  turns: number;
  x: number;
  y: number;
  /** How far it is on the way to the next row, 0 to 1. */
  step: number;
  speed: number;
  tone: number;
  /** Rows at which it turns, or slides one column, on the way down. */
  turnAt: number;
  slideAt: number;
  slide: number;
};

export type Burst = { x: number; y: number; tone: number };

const RUN = 7;
const CLEAR_S = 0.34;
const SETTLE_S = 0.09;

export function createField(layout: Layout, random: () => number) {
  const { cols, rows, left, right, top, layers } = layout;
  const owner = new Int32Array(cols * rows);
  const tones = new Map<number, number>();
  const falling: Falling[] = [];
  let clearing: { index: number; tone: number }[] = [];
  let clearClock = 0;
  let settleClock = 0;
  let unsettled = false;
  let wait = 0;
  let focus = 0;
  let focusClock = 0;
  let nextId = 1;
  const stats = { landed: 0, clears: 0, settles: 0 };

  const between = (from: number, to: number) => from + random() * (to - from);
  const below = (n: number) => Math.floor(random() * n);

  // The roof is uneven: in some stretches pieces bite one row into the chart's padding.
  const sink: number[] = [];
  while (sink.length < cols) sink.push(...Array<number>(3 + below(6)).fill(random() < 0.4 ? 1 : 0));

  const chart = (x: number, y: number) => x >= left + 1 && x < right - 1 && y >= top + sink[x];
  const solid = (x: number, y: number) => x < 0 || x >= cols || y >= rows || chart(x, y);
  const taken = (x: number, y: number) => y >= 0 && owner[y * cols + x] !== 0;

  const cellsOf = (p: { shape: number; turns: number; x: number; y: number }) =>
    SHAPES[p.shape][p.turns % 4].map(([x, y]) => [p.x + x, p.y + y] as const);

  /** Free of walls and of everything that has landed. */
  const fits = (shape: number, turns: number, px: number, py: number) =>
    SHAPES[shape][turns % 4].every(([x, y]) => !solid(px + x, py + y) && !taken(px + x, py + y));

  const clear = (shape: number, turns: number, px: number, py: number, self: number) => {
    const cells = cellsOf({ shape, turns, x: px, y: py });
    return falling.every((other) => other.id === self || cellsOf(other).every(([ox, oy]) => cells.every(([x, y]) => x !== ox || y !== oy)));
  };

  const count = () => owner.reduce((n, id) => n + (id ? 1 : 0), 0);

  /** Marks cells to burst. They stay in place, fading, until the clock runs out. */
  const burst = (indices: number[]) => {
    const bursts: Burst[] = [];
    for (const index of indices) {
      if (!owner[index] || clearing.some((c) => c.index === index)) continue;
      const tone = tones.get(owner[index]) ?? 0;
      clearing.push({ index, tone });
      bursts.push({ x: index % cols, y: Math.floor(index / cols), tone });
    }
    if (bursts.length) {
      stats.clears++;
      clearClock = CLEAR_S;
    }
    return bursts;
  };

  /** Unbroken horizontal runs long enough to count. A narrow gutter asks for less. */
  const runs = () => {
    const found: number[] = [];
    for (let y = 0; y < rows; y++) {
      for (let x = 0; x < cols; x++) {
        if (!owner[y * cols + x]) continue;
        let end = x;
        while (end < cols && owner[y * cols + end]) end++;
        const gutter = end <= left + 1 ? left + 1 : x >= right - 1 ? cols - right + 1 : 0;
        if (end - x >= (gutter ? Math.max(4, Math.min(RUN, gutter)) : RUN)) for (let i = x; i < end; i++) found.push(y * cols + i);
        x = end;
      }
    }
    return found;
  };

  /** A pile that has grown too tall, or a field too full, breaks up around one spot. */
  const overgrowth = () => {
    let spot = owner.findIndex((id, index) => id !== 0 && Math.floor(index / cols) < top - layers);
    if (spot < 0) {
      if (count() <= layout.maxCells) return [];
      const occupied = [...owner.keys()].filter((index) => owner[index]);
      spot = occupied[below(occupied.length)];
    }
    const sx = spot % cols;
    const sy = Math.floor(spot / cols);
    return [...owner.keys()].filter((index) => Math.abs((index % cols) - sx) <= 3 && Math.abs(Math.floor(index / cols) - sy) <= 2);
  };

  /** Moves every unsupported fragment down one row. A fragment is what is left of one piece, still joined. */
  const settle = () => {
    const seen = new Set<number>();
    let moved = false;
    for (let start = owner.length - 1; start >= 0; start--) {
      const id = owner[start];
      if (!id || seen.has(start)) continue;
      const fragment = [start];
      seen.add(start);
      for (let i = 0; i < fragment.length; i++) {
        const at = fragment[i];
        const x = at % cols;
        for (const next of [x > 0 ? at - 1 : -1, x < cols - 1 ? at + 1 : -1, at - cols, at + cols]) {
          if (next >= 0 && next < owner.length && owner[next] === id && !seen.has(next)) {
            seen.add(next);
            fragment.push(next);
          }
        }
      }
      const members = new Set(fragment);
      const free = fragment.every((at) => {
        const x = at % cols;
        const y = Math.floor(at / cols) + 1;
        return !solid(x, y) && (!owner[at + cols] || members.has(at + cols)) && !falling.some((p) => cellsOf(p).some(([px, py]) => px === x && py === y));
      });
      if (!free) continue;
      for (const at of fragment) owner[at] = 0;
      for (const at of fragment) {
        owner[at + cols] = id;
        seen.add(at + cols);
      }
      moved = true;
    }
    return moved;
  };

  /** Where a piece dropped from here would come to rest, and how good that is. */
  const judge = (shape: number, turns: number, x: number) => {
    let y = -3;
    if (!fits(shape, turns, x, y)) return null;
    while (fits(shape, turns, x, y + 1)) y++;
    const cells = cellsOf({ shape, turns, x, y });
    const high = Math.min(...cells.map(([, cy]) => cy));
    if (high < Math.max(0, top - layers)) return null;
    let score = 0;
    for (const [cx, cy] of cells) {
      for (const way of [-1, 1]) for (let i = cx + way; i >= 0 && i < cols && taken(i, cy); i += way) score += 0.4;
      // A hole left underneath.
      if (!solid(cx, cy + 1) && !taken(cx, cy + 1) && !cells.some(([ox, oy]) => ox === cx && oy === cy + 1)) score -= 1.5;
    }
    return score;
  };

  const spawn = () => {
    const tries: { shape: number; turns: number; x: number; score: number }[] = [];
    for (let i = 0; i < 24 && tries.length < 6; i++) {
      const shape = below(SHAPES.length);
      const turns = below(4);
      // Most pieces crowd the current hot spot, which wanders, so one side grows while another empties.
      const x = random() < 0.85 ? Math.round(focus + between(-5, 5)) : below(cols);
      const score = judge(shape, turns, x);
      if (score !== null && clear(shape, turns, x, -3, 0)) tries.push({ shape, turns, x, score });
    }
    if (!tries.length) return;
    // Not every move is a good one.
    const choice = random() < 0.3 ? tries[0] : tries.reduce((a, b) => (b.score > a.score ? b : a));
    const tone = random();
    const turns = random() < 0.45 ? 1 : 0;
    const slide = random() < 0.35 ? (random() < 0.5 ? -1 : 1) : 0;
    falling.push({
      id: nextId++,
      shape: choice.shape,
      turns: (choice.turns + 4 - turns) % 4,
      x: choice.x - slide,
      y: -3,
      step: 0,
      speed: between(5, 10),
      tone: tone < 0.34 ? 0 : tone < 0.6 ? 1 : tone < 0.78 ? 2 : tone < 0.91 ? 3 : 4,
      turnAt: turns ? below(Math.max(1, top - 2)) : Infinity,
      slideAt: slide ? below(Math.max(1, top - 1)) : Infinity,
      slide,
    });
  };

  const land = (piece: Falling) => {
    falling.splice(falling.indexOf(piece), 1);
    const cells = cellsOf(piece);
    // No room on screen: it just goes.
    if (cells.some(([, y]) => y < 0)) return [];
    for (const [x, y] of cells) owner[y * cols + x] = piece.id;
    tones.set(piece.id, piece.tone);
    stats.landed++;
    const full = runs();
    return burst(full.length ? full : overgrowth());
  };

  const drop = (piece: Falling, dt: number) => {
    piece.step += piece.speed * dt;
    while (piece.step >= 1) {
      if (piece.y >= piece.turnAt && fits(piece.shape, piece.turns + 1, piece.x, piece.y) && clear(piece.shape, piece.turns + 1, piece.x, piece.y, piece.id)) {
        piece.turns = (piece.turns + 1) % 4;
        piece.turnAt = Infinity;
      }
      if (piece.y >= piece.slideAt && fits(piece.shape, piece.turns, piece.x + piece.slide, piece.y) && clear(piece.shape, piece.turns, piece.x + piece.slide, piece.y, piece.id)) {
        piece.x += piece.slide;
        piece.slideAt = Infinity;
      }
      // Nothing lands on cells that are about to vanish, or on a piece still in the air: it waits.
      if (!fits(piece.shape, piece.turns, piece.x, piece.y + 1)) {
        if (clearing.length) break;
        return land(piece);
      }
      if (!clear(piece.shape, piece.turns, piece.x, piece.y + 1, piece.id)) break;
      piece.y++;
      piece.step--;
    }
    piece.step = Math.min(piece.step, 1);
    return [];
  };

  /** Advances the game. Returns the cells that started to burst. */
  const tick = (dt: number): Burst[] => {
    const bursts: Burst[] = [];
    focusClock -= dt;
    if (focusClock <= 0) {
      // Right gutter, roof or left gutter, never evenly.
      const zone = random();
      focus = zone < 0.45 ? between(right - 2, cols - 1) : zone < 0.8 ? between(left, right) : between(0, left);
      focusClock = between(5, 11);
    }
    wait -= dt;
    if (wait <= 0) {
      if (falling.length < layout.maxFalling) spawn();
      wait = between(0.4, 1.3);
    }
    if (clearing.length) {
      clearClock -= dt;
      if (clearClock <= 0) {
        for (const { index } of clearing) owner[index] = 0;
        clearing = [];
        unsettled = true;
        settleClock = SETTLE_S;
      }
    } else if (unsettled) {
      settleClock -= dt;
      if (settleClock <= 0) {
        settleClock = SETTLE_S;
        if (settle()) stats.settles++;
        else {
          unsettled = false;
          bursts.push(...burst(runs()));
        }
      }
    }
    for (const piece of [...falling]) bursts.push(...drop(piece, dt));
    return bursts;
  };

  return {
    layout,
    tick,
    stats,
    owner,
    falling,
    cellsOf,
    chart,
    toneOf: (id: number) => tones.get(id) ?? 0,
    /** 1 while a cell is whole, falling to 0 as it bursts; 1 for every cell that is not bursting. */
    fade: (index: number) => (clearing.some((c) => c.index === index) ? Math.max(0, clearClock / CLEAR_S) : 1),
    /** A falling piece is drawn between rows only when it really can move on. */
    gliding: (piece: Falling) => fits(piece.shape, piece.turns, piece.x, piece.y + 1) && clear(piece.shape, piece.turns, piece.x, piece.y + 1, piece.id),
  };
}

/** Small seeded generator (mulberry32), so the first and the static compositions are repeatable. */
export function seeded(seed: number) {
  return () => {
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
