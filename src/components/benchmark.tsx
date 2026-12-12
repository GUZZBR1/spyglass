"use client";

import { useCallback, useEffect, useRef, useState } from "react";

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
const DURATION = 4200;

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
  // The race clock is a score: it climbs to the top result and each piece stops at its own.
  const [clock, setClock] = useState(TOP);
  const [racing, setRacing] = useState(false);
  const frame = useRef(0);
  const board = useRef<HTMLDivElement>(null);

  const stop = useCallback(() => {
    cancelAnimationFrame(frame.current);
    setRacing(false);
  }, []);

  const play = useCallback(() => {
    cancelAnimationFrame(frame.current);
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return setClock(TOP);
    let start = 0;
    setRacing(true);
    const tick = (now: number) => {
      start ||= now;
      const t = Math.min(1, (now - start) / DURATION);
      setClock(t * TOP);
      if (t < 1) frame.current = requestAnimationFrame(tick);
      else setRacing(false);
    };
    frame.current = requestAnimationFrame(tick);
  }, []);

  // Starts once, the first time the board is on screen.
  useEffect(() => {
    const element = board.current;
    if (!element) return;
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (!entry.isIntersecting) return;
        observer.disconnect();
        play();
      },
      { threshold: 0.5 },
    );
    observer.observe(element);
    return () => {
      observer.disconnect();
      cancelAnimationFrame(frame.current);
    };
  }, [play]);

  return (
    <section className="band" id="benchmark">
      <div className="wrap bench">
        <div className="bench-side">
          <h2>Segmentation accuracy</h2>
          <p>SA-Co/Gold: find and mask every instance of a concept named in text.</p>
          <dl>
            <div><dt>Metric</dt><dd>mask cgF1</dd></div>
            <div><dt>Published by</dt><dd>Meta, authors of SAM 3</dd></div>
            <div><dt>Spyglass</dt><dd>not yet evaluated</dd></div>
          </dl>
          <a href="https://github.com/facebookresearch/sam3#sa-co-dataset">SAM 3 results →</a>
          <div className="controls">
            <button type="button" onClick={play}>
              ▷ Play race
            </button>
            <output>{clock.toFixed(1)}</output>
            <input
              type="range"
              min={0}
              max={TOP}
              step={0.1}
              value={clock}
              aria-label="Race position, in score points"
              onChange={(event) => {
                stop();
                setClock(Number(event.target.value));
              }}
            />
          </div>
          <details>
            <summary>How the race works</summary>
            <p>A score counter climbs from zero. Each piece stops at its published score, so the distance it travels is proportional to it.</p>
          </details>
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
                    <span className={racing && !arrived && !ghost ? "runner moving" : "runner"}>
                      <Piece cells={row.shape} turn={ghost || arrived ? 0 : Math.floor(at / 4) % 4} ghost={ghost} />
                    </span>
                    {arrived && racing && <span className="burst" />}
                  </span>
                  <b>{ghost ? "not measured" : at.toFixed(1)}</b>
                </li>
              );
            })}
          </ol>
          <p className="kicker">Human is the reference annotator score. *As marked in the source table.</p>
        </div>
      </div>
    </section>
  );
}
