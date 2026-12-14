import type { Background, Level } from "./terminal.js";

export type Role = "mark" | "name" | "tagline";

/** SGR parameters for 16, 256 and truecolor. The light "mark" is the brand blue, #3F3DA1
 *  (--brand in src/app/globals.css); on dark it is lifted to #818CF8 to stay visible.
 *  An unknown background gets #6366F1, readable on black and on white (about 4.5:1 on both), and
 *  the terminal's own foreground for the tagline. The name takes the terminal's own foreground, so it reads on any background. */
const COLORS: Record<Background, Record<Role, [string, string, string]>> = {
  dark: {
    mark: ["94", "38;5;105", "38;2;129;140;248"],
    name: ["1", "1", "1"],
    tagline: ["", "38;5;248", "38;2;169;169;184"],
  },
  unknown: {
    mark: ["34", "38;5;63", "38;2;99;102;241"],
    name: ["1", "1", "1"],
    tagline: ["", "", ""],
  },
  light: {
    mark: ["34", "38;5;61", "38;2;63;61;161"],
    name: ["1", "1", "1"],
    tagline: ["", "38;5;60", "38;2;85;84;122"],
  },
};

export function paint(role: Role, text: string, level: Level, background: Background): string {
  const code = level === 0 ? "" : COLORS[background][role][level - 1];
  return code ? `\x1b[${code}m${text}\x1b[0m` : text;
}
