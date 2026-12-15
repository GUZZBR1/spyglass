import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { after, describe, test } from "node:test";
import { fileURLToPath } from "node:url";
import { bitmap, glyphs } from "../dist/banner/geometry.js";
import { layout, nextSteps, width } from "../dist/banner/layout.js";
import { colorLevel } from "../dist/banner/terminal.js";
import { paint } from "../dist/banner/theme.js";

const CLI = fileURLToPath(new URL("../dist/index.js", import.meta.url));
const INSTALL = fileURLToPath(new URL("../../public/install", import.meta.url));
const PLAIN = "      ███ ███\n      ▀▀▀ ▀▀▀  spyglass\n  ███ ███      Label by naming what to find.\n  ▀▀▀ ▀▀▀\n";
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
    assert.equal(lines[1].indexOf("spyglass"), lines[2].indexOf("Label"));
  }
  assert.deepEqual(layout(40, plain),
    ["      ███ ███", "      ▀▀▀ ▀▀▀", "  ███ ███", "  ▀▀▀ ▀▀▀", "", "  spyglass", "  Label by naming what to find."]);
  for (let columns = 0; columns <= 120; columns++)
    for (const line of layout(columns, plain)) assert.ok(width(line) <= columns, `${columns}: ${line}`);
});

test("color levels come from what the terminal announces", () => {
  assert.deepEqual([1, 4, 8, 24].map((depth) => colorLevel(depth, {})), [0, 1, 1, 2]);
  assert.equal(colorLevel(8, { WT_SESSION: "1" }), 2);
  for (const env of [{ NO_COLOR: "" }, { TERM: "dumb" }]) assert.equal(colorLevel(24, env), 0);
});

test("the mark is the logo's lilac, never blue, and plain when monochrome", () => {
  assert.equal(paint("mark", "x", 2), "\x1b[38;2;175;166;252mx\x1b[0m");
  assert.equal(paint("mark", "x", 1), "\x1b[38;5;147mx\x1b[0m");
  for (const role of ["mark", "name", "tagline"]) assert.equal(paint(role, "x", 0), "x");
  assert.equal(width(paint("mark", "██ ██", 2)), 5);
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

  test("truecolor, the 256 fallback, and no ANSI at all for NO_COLOR or TERM=dumb", () => {
    assert.match(cli([], { COLORTERM: "truecolor" }).out, /\x1b\[38;2;175;166;252m/);
    for (const TERM of ["xterm", "xterm-256color"]) assert.match(cli([], { TERM }).out, /\x1b\[38;5;147m/);
    for (const env of [{ NO_COLOR: "" }, { TERM: "dumb" }]) assert.equal(cli([], env).out, START);
  });

  test("a 40-column terminal gets the stacked banner", () => {
    assert.ok(cli([], { NO_COLOR: "1" }, 40).out.startsWith("      ███ ███\n      ▀▀▀ ▀▀▀\n  ███ ███\n  ▀▀▀ ▀▀▀\n\n  spyglass\n"));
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

  test("the install script ends with the same banner as the CLI, only at a terminal", () => {
    const bin = mkdtempSync(join(home, "bin-"));
    for (const name of ["npm", "spyglass"]) writeFileSync(join(bin, name), "#!/bin/sh\n", { mode: 0o755 });
    const PATH = `${bin}:${process.env.PATH}`;
    // Piped into sh, as `curl ... | sh` does: stdin is not a terminal, stdout is.
    const install = (env, columns) => spawnSync("script", ["-qec", `stty cols ${columns}; cat ${quote(INSTALL)} | sh`, "/dev/null"],
      { env: environment({ PATH, ...env }), encoding: "utf8" }).stdout.replaceAll("\r\n", "\n");
    for (const env of [{ NO_COLOR: "1" }, { TERM: "dumb" }, { COLORTERM: "truecolor" }, { TERM: "xterm-256color" }])
      for (const columns of [80, 40]) {
        const help = cli(["--help"], env, columns).out;
        const banner = help.slice(0, help.indexOf("\nTurn a video"));
        const out = install(env, columns);
        assert.ok(out.endsWith(`Coding agents: read https://spyglass-roan.vercel.app/skill.md and follow its contextual bootstrap after setup.\n\n${banner}`), JSON.stringify({ env, columns, out, banner }));
      }
    const piped = spawnSync("sh", [INSTALL], { env: environment({ PATH, COLORTERM: "truecolor" }), encoding: "utf8" });
    assert.equal(piped.status, 0);
    assert.match(piped.stdout, /Coding agents: read https:\/\/spyglass-roan\.vercel\.app\/skill\.md and follow its contextual bootstrap after setup\./);
    assert.doesNotMatch(piped.stdout + piped.stderr, /[█▄▀]|\x1b/);
  });
});
