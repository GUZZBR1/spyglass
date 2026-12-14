import { stripVTControlCharacters } from "node:util";
import { glyphs } from "./geometry.js";
import type { Role } from "./theme.js";

export const NAME = "Spyglass";
export const TAGLINE = "Label by naming what to find.";
const MARGIN = "  "; // the same as the start screen's lines below the banner
const GUTTER = "  ";

/** Columns a string occupies. Every character drawn here is one column wide. */
export const width = (text: string): number => [...stripVTControlCharacters(text)].length;

/** Side by side when it fits, stacked when narrow, never wider than the terminal. */
export function layout(columns: number, paint: (role: Role, text: string) => string): string[] {
  const mark = glyphs();
  const text: [Role, string][] = [["name", NAME], ["tagline", TAGLINE]];
  const markWidth = width(mark[0]);
  const textWidth = Math.max(...text.map(([, line]) => width(line)));
  if (columns >= width(MARGIN + GUTTER) + markWidth + textWidth) {
    // Two lines of text beside the middle two of the mark's three and a half.
    const first = Math.floor((mark.length - text.length) / 2);
    return mark.map((row, i) => {
      const beside = text[i - first];
      return MARGIN + (beside ? paint("mark", row) + GUTTER + paint(...beside) : paint("mark", row.trimEnd()));
    });
  }
  const fits = (line: string) => width(MARGIN + line) <= columns;
  const drawing = fits(mark[0]) ? [...mark.map((row) => MARGIN + paint("mark", row.trimEnd())), ""] : [];
  return [...drawing, ...text.filter(([, line]) => fits(line)).map(([role, line]) => MARGIN + paint(role, line))];
}

const STEPS: [string, string][] = [["Get started", 'spyglass join "<invite link>"'], ["All commands", "spyglass --help"]];

/** The start screen's next steps: one line each, or the command under its label when that would
 *  wrap. A command is never cut or split. */
export function nextSteps(columns: number): string[] {
  const label = Math.max(...STEPS.map(([title]) => title.length)) + 2;
  const inline = STEPS.map(([title, command]) => MARGIN + title.padEnd(label) + command);
  if (inline.every((line) => width(line) <= columns)) return inline;
  return STEPS.flatMap(([title, command]) => [MARGIN + title, MARGIN + MARGIN + command]);
}
