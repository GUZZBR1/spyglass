/** What the terminal says it can do. Nothing is forced that it does not announce. */
export type Level = 0 | 1 | 2 | 3; // monochrome, 16 colors, 256 colors, truecolor
export type Background = "dark" | "light" | "unknown";

type Env = Record<string, string | undefined>;

export function colorLevel(depth: number, env: Env): Level {
  if (env.NO_COLOR !== undefined || env.TERM === "dumb" || depth <= 1) return 0;
  if (depth >= 24 || env.WT_SESSION !== undefined) return 3; // Windows Terminal omits COLORTERM
  return depth >= 8 ? 2 : 1;
}

/** COLORFGBG ("15;0": foreground;background) is the only hint available without querying the terminal. */
export function background(env: Env): Background {
  const color = env.COLORFGBG?.split(";").at(-1);
  if (!color || !/^([0-9]|1[0-5])$/.test(color)) return "unknown";
  return color === "7" || Number(color) >= 9 ? "light" : "dark";
}
