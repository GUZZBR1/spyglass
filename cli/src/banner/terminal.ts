/** What the terminal can do. public/install applies the same rules in shell. */
export type Level = 0 | 1 | 2; // monochrome, 256 colors, truecolor

type Env = Record<string, string | undefined>;

export function colorLevel(depth: number, env: Env): Level {
  if (env.NO_COLOR !== undefined || env.TERM === "dumb" || depth <= 1) return 0;
  return depth >= 24 || env.WT_SESSION !== undefined ? 2 : 1; // Windows Terminal omits COLORTERM
}
