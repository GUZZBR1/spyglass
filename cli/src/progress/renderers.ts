/** The ways the same state reaches stderr. None of them writes to stdout. */
import { stripVTControlCharacters } from "node:util";
import { fraction, type State, type Step } from "./model.js";
import { ACCENT, color, draw, newBoard, pieces, SEGMENT_COLUMNS, settled, SKY_ROWS, step, type Board, type Level } from "./tetris.js";

export type Output = { write(text: string): unknown; columns?: number; rows?: number; on?(event: "resize", listener: () => void): unknown; off?(event: "resize", listener: () => void): unknown };

export interface Renderer {
  /** The state changed. */
  update(state: State): void;
  /** A line that must survive the drawing. */
  log(line: string): void;
  /** Stops animating and restores the cursor, leaving what is on screen. */
  release?(): void;
  close(state: State): void;
}

const MARGIN = "  ";
const FRAME_MS = 110; // about 9 frames a second

const percent = (value: number) => Math.floor(value * 100 + 1e-9);
const counts = (state: State) => {
  const value = fraction(state);
  if (value === null) return "";
  return state.total ? `${state.processed}/${state.total} · ${percent(value)}%` : `${percent(value)}%`;
};
/** Cuts to one column short of the width, so a line never wraps and can be redrawn. */
const clip = (text: string, columns: number) => [...text].length < columns ? text : [...text].slice(0, Math.max(0, columns - 1)).join("");

const SPINNER = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏";
const ICONS = { done: "✓", failed: "✗", pending: "○", active: "" };

/** The classic Windows console's fonts have no ▰▱: it gets squares they do have. */
export const barGlyphs = (env: Record<string, string | undefined>, platform: string): [string, string] =>
  (platform === "win32" || env.WSL_DISTRO_NAME) && !env.WT_SESSION && !env.TERM_PROGRAM ? ["■", "□"] : ["▰", "▱"];

/** `Labeling frames  ▰▰▰▱▱▱  30/50 · 60%` on one line. */
export function compactLine(state: State, columns: number, level: Level, tick: number, [on, off]: [string, string] = ["▰", "▱"]): string {
  const value = fraction(state);
  const title = state.headline.replace(/ — \d+\/\d+$/, "");
  const tail = value === null ? SPINNER[tick % SPINNER.length] : counts(state);
  const room = columns - title.length - tail.length - 6;
  const width = Math.min(20, room);
  if (width < 4) return clip(`${value === null ? title : tail} ${value === null ? tail : title}`, columns);
  const filled = value === null ? 0 : Math.floor(value * width + 1e-9);
  const bar = color(ACCENT, level) + on.repeat(filled) + (level ? "\x1b[0m\x1b[2m" : "") + off.repeat(width - filled) + (level ? "\x1b[0m" : "");
  return `${title}  ${bar}  ${tail}`;
}

/** Sky, bar, headline and checklist, as many lines as it takes. */
export function fullLines(state: State, board: Board, segments: number, columns: number, level: Level, tick: number): string[] {
  const value = fraction(state);
  const width = segments * SEGMENT_COLUMNS * 2;
  const right = counts(state) + (state.failed ? ` · ${state.failed} failed` : "");
  const title = `${state.headline.replace(/ — \d+\/\d+$/, "")}${value === null || value < 1 ? "..." : ""}`;
  const headline = title + " ".repeat(Math.max(2, width - title.length - right.length)) + right;
  const icon = (s: Step) => {
    if (s.status === "pending") return `${level ? "\x1b[2m" : ""}${ICONS.pending} ${clip(s.text, columns - 4)}${level ? "\x1b[0m" : ""}`;
    const glyph = s.status === "active" ? SPINNER[tick % SPINNER.length] : ICONS[s.status];
    return `${color(ACCENT, level)}${glyph}${level ? "\x1b[0m" : ""} ${clip(s.text, columns - 4)}`;
  };
  const picture = draw(board, segments, level, value);
  return [
    // A finished or stopped picture has nothing falling, so the empty sky is dropped.
    ...(board.drop < 0 ? [] : picture.slice(0, SKY_ROWS)),
    ...picture.slice(SKY_ROWS),
    clip(headline.trimEnd(), columns - MARGIN.length), "",
    ...state.steps.map(icon),
  ].map((line) => MARGIN + line);
}

/** Redraws a block of lines in place. Used by the full and compact renderers. */
function animated(out: Output, hideCursor: boolean, compose: (state: State, board: Board, tick: number) => { lines: string[]; board: Board },
  final: (state: State) => string[]): Renderer {
  let state: State | null = null, board = newBoard(), tick = 0, drawn: number[] = [];
  const rows = () => drawn.reduce((n, width) => n + Math.max(1, Math.ceil(width / (out.columns || 80))), 0);
  // The cursor rests on the block's last line: go to its first, then clear downwards.
  const erase = () => {
    if (!drawn.length) return "";
    const up = rows() - 1;
    drawn = [];
    return `\r${up ? `\x1b[${up}A` : ""}\x1b[J`;
  };
  const show = (lines: string[]) => {
    const text = erase() + lines.join("\n");
    drawn = lines.map((line) => stripVTControlCharacters(line).length);
    out.write(text);
  };
  let timer: NodeJS.Timeout | undefined;
  const frame = () => {
    if (!state || !timer) return;
    const next = compose(state, board, tick++);
    board = next.board;
    show(next.lines);
  };

  const restore = () => { if (hideCursor) out.write("\x1b[?25h"); };
  const start = () => {
    if (timer) return;
    if (hideCursor) out.write("\x1b[?25l");
    timer = setInterval(frame, FRAME_MS);
    timer.unref();
    out.on?.("resize", frame);
    process.on("exit", restore);
  };
  const stop = () => {
    if (!timer) return;
    clearInterval(timer);
    timer = undefined;
    out.off?.("resize", frame);
    process.removeListener("exit", restore);
  };

  return {
    update(next) {
      if (next.jobId !== state?.jobId) board = newBoard();
      state = next;
      if (!timer) { start(); frame(); }
    },
    log(line) {
      out.write(`${erase()}${line}\n`);
      frame();
    },
    release() {
      if (!timer) return;
      stop();
      if (drawn.length) out.write("\n");
      drawn = [];
      restore();
    },
    close(last) {
      if (!timer) return;
      stop();
      show(final(last));
      out.write("\n");
      drawn = [];
      restore();
    },
  };
}

export function compactRenderer(out: Output, level: Level, glyphs?: [string, string]): Renderer {
  const line = (state: State, tick: number) => compactLine(state, out.columns || 80, level, tick, glyphs);
  return animated(out, false, (state, board, tick) => ({ lines: [line(state, tick)], board }), (state) => [line(state, 0)]);
}

export function fullRenderer(out: Output, level: Level, glyphs?: [string, string]): Renderer {
  const fit = (state: State) => {
    const columns = out.columns || 80;
    const segments = columns >= 52 ? 2 : columns >= 28 ? 1 : 0;
    // Too small for the whole block, or resized to be: one line until it fits again.
    return (out.rows || 24) > SKY_ROWS + 6 + state.steps.length ? segments : 0;
  };
  return animated(out, true, (state, board, tick) => {
    const segments = fit(state), columns = out.columns || 80;
    if (!segments) return { lines: [compactLine(state, columns, level, tick, glyphs)], board };
    const all = pieces(segments), value = fraction(state);
    const stopped = state.steps.some((s) => s.status === "failed");
    const next = stopped || value === 1 ? settled(all, value) : step(board, all, value);
    return { lines: fullLines(state, next, segments, columns, level, tick), board: next };
  }, (state) => {
    const segments = fit(state), columns = out.columns || 80;
    return segments ? fullLines(state, settled(pieces(segments), fraction(state)), segments, columns, level, 0) : [compactLine(state, columns, level, 0, glyphs)];
  });
}

const HEARTBEAT_MS = 60_000;

/** One ASCII line per new step, per 10% of progress, or per minute of silence. */
export function plainRenderer(out: Output, now = Date.now): Renderer {
  const said = new Set<string>();
  let at = now(), last = "";
  const say = (line: string) => {
    at = now();
    last = line;
    out.write(`[spyglass] ${line}\n`);
  };
  const once = (key: string, line: string) => {
    if (said.has(key)) return;
    said.add(key);
    say(line);
  };
  const ascii = (text: string) => text.replaceAll("—", "-");
  const bar = (state: State) => {
    const value = fraction(state)!;
    const filled = Math.floor(value * 10 + 1e-9);
    return `[${"#".repeat(filled)}${"-".repeat(10 - filled)}] ${state.processed}/${state.total} (${percent(value)}%)${state.failed ? `, ${state.failed} failed` : ""}`;
  };
  const report = (state: State) => {
    for (const s of state.steps) {
      if (s.status !== "done" && s.status !== "failed") continue;
      // The count it ended on comes first, even when no poll saw the last frames.
      if (s.id === state.current && (s.id === "label" || s.id === "discover") && state.total)
        once(`${state.jobId}:${Math.floor(percent(fraction(state)!) / 10)}`, bar(state));
      once(`${s.id}:${s.status}`, ascii(s.text));
    }
    const active = state.steps.find((s) => s.status === "active");
    if (!active) return;
    const value = fraction(state);
    const counting = state.total !== null && (active.id === "label" || active.id === "discover");
    if (counting) {
      once(`${state.jobId}:${Math.floor(percent(value!) / 10)}`, bar(state));
    } else once(`${state.jobId}:${active.id}:${active.text.replace(/[\d/]+.*$/, "")}`, ascii(active.text));
    if (now() - at >= HEARTBEAT_MS) say(counting ? bar(state) : last || ascii(active.text));
  };
  return {
    update: report,
    log: (line) => say(line),
    close: report,
  };
}
