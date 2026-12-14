import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { after, describe, test } from "node:test";
import { fileURLToPath } from "node:url";
import { bitmap, glyphs } from "../dist/banner/geometry.js";
import { layout, nextSteps, width } from "../dist/banner/layout.js";
import { background, colorLevel } from "../dist/banner/terminal.js";
import { paint } from "../dist/banner/theme.js";

const CLI = fileURLToPath(new URL("../dist/index.js", import.meta.url));
const PLAIN = "      ███ ███\n      ▀▀▀ ▀▀▀  Spyglass\n  ███ ███      Label by naming what to find.\n  ▀▀▀ ▀▀▀\n";
const START = `${PLAIN}\n  Get started   spyglass join "<invite link>"\n  All commands  spyglass --help\n`;
const plain = (_role, text) => text;

test("four 3x3 tiles, one pixel apart in both directions", () => {
  assert.deepEqual(bitmap().map((row) => row.map((on) => (on ? "#" : ".")).join("")),
    ["....###.###", "....###.###", "....###.###", "...........", "###.###....", "###.###....", "###.###...."]);
  assert.deepEqual(glyphs(), ["    ███ ███", "    ▀▀▀ ▀▀▀", "███ ███    ", "▀▀▀ ▀▀▀    "]);
});

test("layout: aligned text, one left margin, never wider than the terminal", () => {
  for (const columns of [120, 80, 60]) {
    const lines = layout(columns, plain);
    assert.equal(`${lines.join("\n")}\n`, PLAIN);
    assert.equal(lines[1].indexOf("Spyglass"), lines[2].indexOf("Label"));
  }
  assert.deepEqual(layout(40, plain),
    ["      ███ ███", "      ▀▀▀ ▀▀▀", "  ███ ███", "  ▀▀▀ ▀▀▀", "", "  Spyglass", "  Label by naming what to find."]);
  for (let columns = 0; columns <= 120; columns++)
    for (const line of layout(columns, plain)) assert.ok(width(line) <= columns, `${columns}: ${line}`);
});

test("color levels and background come only from what the terminal announces", () => {
  assert.deepEqual([1, 4, 8, 24].map((depth) => colorLevel(depth, {})), [0, 1, 2, 3]);
  assert.equal(colorLevel(8, { WT_SESSION: "1" }), 3);
  for (const env of [{ NO_COLOR: "" }, { TERM: "dumb" }]) assert.equal(colorLevel(24, env), 0);
  assert.deepEqual([undefined, "default;default", "15;0", "0;8", "0;15", "0;default;7"].map((COLORFGBG) => background({ COLORFGBG })),
    ["unknown", "unknown", "dark", "dark", "light", "light"]);
});

test("the palette: brand blue on light, lifted on dark, nothing when monochrome", () => {
  assert.match(paint("mark", "x", 3, "dark"), /38;2;129;140;248m/);
  assert.match(paint("mark", "x", 3, "light"), /38;2;63;61;161m/);
  assert.match(paint("mark", "x", 3, "unknown"), /38;2;99;102;241m/);
  assert.equal(paint("tagline", "x", 3, "unknown"), "x");
  assert.match(paint("mark", "x", 2, "dark"), /38;5;105m/);
  assert.match(paint("mark", "x", 1, "light"), /\[34m/);
  for (const role of ["mark", "name", "tagline"]) assert.equal(paint(role, "x", 0, "dark"), "x");
  assert.equal(width(paint("mark", "██ ██", 3, "dark")), 5);
});

const home = mkdtempSync(join(tmpdir(), "spyglass-banner-"));
after(() => rmSync(home, { recursive: true, force: true }));
const environment = (extra) => ({ HOME: home, PATH: process.env.PATH, TERM: "xterm", ...extra });
const quote = (value) => `'${value.replaceAll("'", `'\\''`)}'`;
/** Runs under util-linux `script`, which gives the child a real terminal of the given width. */
const cli = (args, env = {}, columns = 80) => {
  const command = `stty cols ${columns}; ${[process.execPath, CLI, ...args].map(quote).join(" ")}`;
  const run = spawnSync("script", ["-qec", command, "/dev/null"], { env: environment(env), encoding: "utf8" });
  return { status: run.status, out: run.stdout.replaceAll("\r\n", "\n") };
};

describe("in a terminal", { skip: process.platform !== "linux" && "needs util-linux script" }, () => {
  test("a bare spyglass shows the start screen and exits 0", () => {
    const run = cli([], { NO_COLOR: "1" });
    assert.equal(run.out, START);
    assert.equal(run.status, 0);
  });

  test("16, 256 and truecolor; no ANSI at all for NO_COLOR or TERM=dumb", () => {
    assert.match(cli([]).out, /\x1b\[34m/);
    assert.match(cli([], { TERM: "xterm-256color" }).out, /\x1b\[38;5;63m/);
    assert.match(cli([], { COLORTERM: "truecolor" }).out, /\x1b\[38;2;99;102;241m/);
    for (const env of [{ NO_COLOR: "" }, { TERM: "dumb" }]) assert.equal(cli([], env).out, START);
  });

  test("a 40-column terminal gets the stacked banner", () => {
    assert.ok(cli([], { NO_COLOR: "1" }, 40).out.startsWith("      ███ ███\n      ▀▀▀ ▀▀▀\n  ███ ███\n  ▀▀▀ ▀▀▀\n\n  Spyglass\n"));
  });

  test("narrow terminals put each command under its label, whole and on one line", () => {
    for (const columns of [40, 60, 80, 120]) {
      const out = cli([], { NO_COLOR: "1" }, columns).out;
      assert.ok(out.split("\n").every((line) => width(line) <= columns), `${columns}: ${out}`);
      for (const command of ['spyglass join "<invite link>"', "spyglass --help"]) assert.match(out, new RegExp(`${command}\n`));
    }
    assert.deepEqual(nextSteps(40), ["  Get started", '    spyglass join "<invite link>"', "  All commands", "    spyglass --help"]);
  });

  test("--help starts with the banner, subcommand help does not", () => {
    const help = cli(["--help"], { NO_COLOR: "1" });
    assert.ok(help.out.startsWith(`${PLAIN}\nTurn a video`), help.out);
    assert.doesNotMatch(cli(["annotate", "--help"]).out, /██/);
  });

  test("never without a TTY or with --json, and JSON stays one object", () => {
    for (const args of [[], ["--help"], ["--no-json"], ["--no-json", "--help"]]) {
      const run = spawnSync(process.execPath, [CLI, ...args], { env: environment({ COLORTERM: "truecolor" }), encoding: "utf8" });
      assert.doesNotMatch(run.stdout + run.stderr, /[█▄▀]|\x1b/);
    }
    for (const args of [["--json"], ["--json", "--help"]]) assert.doesNotMatch(cli(args).out, /[█▄▀]|\x1b/);
    assert.equal(JSON.parse(cli(["--json", "nonsense"]).out).error.code, "usage");
  });

  test("work commands and errors stay clean", () => {
    for (const args of [["logout", "--no-such-flag"], ["estimate"], ["nonsense"]]) assert.doesNotMatch(cli(args).out, /██/);
  });
});
