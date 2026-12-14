import type { Level } from "./terminal.js";

export type Role = "mark" | "name" | "tagline";

/** SGR parameters for 256 colors and truecolor. The mark is the logo's lilac, #AFA6FC
 *  (src/app/icon.svg), or 147, its nearest of the 256 colors. The text keeps the terminal's own
 *  foreground, so it reads on any background. */
const COLORS: Record<Role, [string, string]> = {
  mark: ["38;5;147", "38;2;175;166;252"],
  name: ["1", "1"],
  tagline: ["", ""],
};

export function paint(role: Role, text: string, level: Level): string {
  const code = level === 0 ? "" : COLORS[role][level - 1];
  return code ? `\x1b[${code}m${text}\x1b[0m` : text;
}
