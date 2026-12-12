"use client";

import { useEffect, useRef, useState } from "react";

/** Mask cgF1 on SA-Co/Gold, from the SAM 3 README (github.com/facebookresearch/sam3), read 2026-12-12. */
type Row = { model: string; score: number | null; shape: Cells };
type Cells = readonly (readonly [number, number])[];

const ROWS: Row[] = [
  { model: "Human", score: 72.8, shape: [[0, 0], [1, 0], [0, 1], [1, 1]] },
  { model: "SAM 3", score: 54.1, shape: [[0, 0], [1, 0], [2, 0], [1, 1]] },
  { model: "OWLv2*", score: 24.6, shape: [[0, 0], [0, 1], [1, 1], [2, 1]] },
  { model: "DINO-X", score: 21.3, shape: [[0, 1], [1, 1], [1, 0], [2, 0]] },
  { model: "Gemini 2.5", score: 13.0, shape: [[0, 0], [1, 0], [2, 0], [3, 0]] },
  { model: "Spyglass", score: null, shape: [[1, 0], [2, 0], [0, 1], [1, 1]] },
];

const TOP = 72.8;

/** A piece in a fixed 28x28 box, turned by quarter steps while it travels. */
function Piece({ cells, turn, ghost }: { cells: Cells; turn: number; ghost?: boolean }) {
  const cols = Math.max(...cells.map(([x]) => x)) + 1;
  const rows = Math.max(...cells.map(([, y]) => y)) + 1;
  return (
    <svg viewBox="0 0 28 28" width="28" height="28" aria-hidden="true" style={{ transform: `rotate(${turn * 90}deg)` }}>
      {cells.map(([x, y]) => (
        <rect
          key={`${x}-${y}`}
          x={14 - (cols * 7) / 2 + x * 7}
          y={14 - (rows * 7) / 2 + y * 7}
          width="6"
          height="6"
          fill={ghost ? "none" : "currentColor"}
          stroke={ghost ? "currentColor" : "none"}
        />
      ))}
    </svg>
  );
}

export function Benchmark() {
  // The race clock is a score, driven by scrolling: each piece stops at its own.
  const [clock, setClock] = useState(TOP);
  const section = useRef<HTMLElement>(null);
  const bench = useRef<HTMLDivElement>(null);
  const board = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let frame = 0;
    const measure = () => {
      frame = 0;
      if (!section.current || !bench.current || !board.current) return;
      const view = window.innerHeight;
      // Pinned: progress through the tall section. Otherwise: the board's way up the screen.
      const outer = section.current.getBoundingClientRect();
      const progress =
        getComputedStyle(bench.current).position === "sticky"
          ? -outer.top / ((outer.height - view) * 0.85)
          : (view * 0.9 - board.current.getBoundingClientRect().top) / (view * 0.6);
      setClock(Math.min(1, Math.max(0, progress)) * TOP);
    };
    const schedule = () => {
      frame ||= requestAnimationFrame(measure);
    };
    schedule();
    window.addEventListener("scroll", schedule, { passive: true });
    window.addEventListener("resize", schedule);
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("scroll", schedule);
      window.removeEventListener("resize", schedule);
    };
  }, []);

  return (
    <section className="band race" id="benchmark" ref={section}>
      <div className="wrap bench" ref={bench}>
        <div className="bench-side">
          <h2>Segmentation accuracy</h2>
          <p>SA-Co/Gold: find and mask every instance of a concept named in text.</p>
          <dl>
            <div><dt>Metric</dt><dd>mask cgF1</dd></div>
            <div><dt>Published by</dt><dd>Meta, authors of SAM 3</dd></div>
            <div><dt>Spyglass</dt><dd>not yet scored</dd></div>
          </dl>
          <a href="https://github.com/facebookresearch/sam3#sa-co-dataset">SAM 3 results →</a>
          <p className="kicker">Scroll to compare. Each piece stops at its published score.</p>
        </div>

        <div className="board" ref={board}>
          <div className="board-head">
            <span>Higher score goes further</span>
            <span>cgF1</span>
          </div>
          <ol>
            {ROWS.map((row, index) => {
              const ghost = row.score === null;
              const at = Math.min(clock, row.score ?? 0);
              const arrived = !ghost && clock >= row.score!;
              return (
                <li key={row.model} className={ghost ? "ours" : undefined}>
                  <span className="rank">{ghost ? "–" : index + 1}</span>
                  <span className="name">{row.model}</span>
                  <span className="lane" style={{ "--at": at / TOP } as React.CSSProperties}>
                    <span className="runner">
                      <Piece cells={row.shape} turn={ghost || arrived ? 0 : Math.floor(at / 4) % 4} ghost={ghost} />
                    </span>
                    {arrived && <span className="burst" />}
                  </span>
                  <b>{ghost ? "not yet scored" : at.toFixed(1)}</b>
                </li>
              );
            })}
          </ol>
          <p className="kicker">Human is the reference annotator score. *Marked with an asterisk by the source.</p>
        </div>
      </div>
    </section>
  );
}
