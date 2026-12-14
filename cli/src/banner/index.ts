/** The only copy of the Spyglass banner. For people at an interactive terminal: anything that reads
 *  the CLI through a pipe, or asks for --json, gets no drawing and no ANSI. */
import { layout, nextSteps } from "./layout.js";
import { background, colorLevel } from "./terminal.js";
import { paint } from "./theme.js";

const columns = () => process.stdout.columns || 80;

/** What a bare `spyglass` shows a person: the banner and what to do next. "" for everyone else. */
export function startScreen(): string {
  const mark = banner();
  return mark && `${mark}\n${nextSteps(columns()).join("\n")}\n`;
}

export function banner(): string {
  if (!process.stdout.isTTY || process.argv.includes("--json")) return "";
  const level = colorLevel(process.stdout.getColorDepth(), process.env);
  const theme = background(process.env);
  return layout(columns(), (role, text) => paint(role, text, level, theme)).join("\n") + "\n";
}
