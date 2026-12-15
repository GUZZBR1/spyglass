/** Which renderer draws the progress. A TTY alone does not mean someone can watch an animation:
 *  agents, CI and dumb or non-Unicode terminals get plain lines unless the user asks otherwise. */
export const MODES = ["auto", "full", "compact", "plain", "json", "none"] as const;
export type Requested = (typeof MODES)[number];
export type Mode = Exclude<Requested, "auto">;

type Env = Record<string, string | undefined>;
export type Terminal = { isTTY: boolean; columns: number; rows: number; colorDepth: number };

/** Set by an agent's own shell. The list follows std-env's agent detection, plus Antigravity.
 *  Any agent not listed still gets no drawing when it captures the output. */
const AGENT_VARS = ["AI_AGENT", "CLAUDECODE", "CLAUDE_CODE", "CODEX_SANDBOX", "CODEX_THREAD_ID", "CODEX_CI",
  "ANTIGRAVITY_AGENT", "OPENCODE", "GEMINI_CLI", "CURSOR_AGENT", "COPILOT_AGENT", "COPILOT_CLI", "AUGMENT_AGENT",
  "JUNIE_DATA", "JUNIE_SHIM_PATH"];

export const isAgent = (env: Env): boolean => AGENT_VARS.some((name) => env[name] !== undefined);

export function hasUnicode(env: Env, platform: string): boolean {
  if (env.TERM === "linux") return false; // the Linux console font lacks most of these glyphs
  if (platform === "win32") return Boolean(env.WT_SESSION ?? env.TERM_PROGRAM ?? env.TERM);
  return /utf-?8/i.test(env.LC_ALL || env.LC_CTYPE || env.LANG || "");
}

export function selectMode({ requested, json, terminal, env, platform }:
  { requested: Requested; json: boolean; terminal: Terminal; env: Env; platform: string }): Mode {
  const dumb = env.TERM === "dumb";
  if (requested !== "auto") {
    // Cursor movement in a pipe or a log would be noise, so the drawn modes need a terminal.
    return (requested === "full" || requested === "compact") && (!terminal.isTTY || dumb) ? "plain" : requested;
  }
  if (json) return "json";
  const ci = env.CI !== undefined && env.CI !== "" && env.CI !== "false" && env.CI !== "0";
  if (!terminal.isTTY || dumb || ci || isAgent(env) || !hasUnicode(env, platform) || terminal.columns < 24) return "plain";
  if (env.NO_COLOR !== undefined || terminal.colorDepth <= 1 || terminal.columns < 40 || terminal.rows < 14) return "compact";
  return "full";
}
