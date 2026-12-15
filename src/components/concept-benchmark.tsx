"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { BlockField } from "@/components/block-field";
import { BlockNumber } from "@/components/block-number";
import { ROWS } from "@/components/benchmark";
import { TetrisPile } from "@/components/tetris-pile";

/**
 * Concept-batching benchmark, December 2026. Every number is measured and
 * recorded in benchmarks/results/2026-12-14-concept-batch-gt-validation300.json;
 * the full methodology lives in /docs/benchmarks.
 *
 * The animation replays recorded results. It is not live inference, and the
 * values in between are only the bars growing on the way to them.
 */
const STATS = [
  { value: 33, decimals: 0, prefix: "", suffix: "%", label: "Higher throughput", note: "5–10 concepts" },
  { value: 10.4, decimals: 1, prefix: "", suffix: "%", label: "Lower estimated inference cost", note: "per 1,000 frames" },
  { value: 0.05, decimals: 2, prefix: "−", suffix: "pp", label: "Recall variation", note: "against ground truth" },
];

// Images and mean inference latency per frame: by_concept_count_band in the result file.
const BANDS = [
  { concepts: "1–2 concepts", images: 168, serial: 1.0, spyglass: 1.0, serialMs: "270.1", spyglassMs: "269.5" },
  { concepts: "3–4 concepts", images: 80, serial: 1.0, spyglass: 1.12, serialMs: "379.8", spyglassMs: "337.8" },
  { concepts: "5–10 concepts", images: 52, serial: 1.0, spyglass: 1.33, serialMs: "576.8", spyglassMs: "432.6" },
];

/** One axis for every bar. */
const AXIS = 1.33;

const COUNT_MS = 1300;
const RACE_MS = 1800;
/** Reveal order, 120 ms apart: title, the three stats, chart, bars, method. */
const STEP_MS = 120;
const STAT_STEP = 1;
const CHART_STEP = 4;
const BARS_STEP = 5;
const NOTE_STEP = 6;

/** Each bar ends in one of the leaderboard's pieces. All share one cell size: two cells fill a bar's height. */
const BAR_H = 27;
const CELL_GAP = 1;
const PITCH = (BAR_H + CELL_GAP) / 2;
// Top bar to bottom bar. Every shape is at most two rows as it stands; the I lies flat, centred on its bar.
const PIECES = [0, 1, 3, 2, 4, 5].map((row) => {
  const cells = ROWS[row].shape;
  const [cols, rows] = [0, 1].map((axis) => Math.max(...cells.map((cell) => cell[axis])) + 1);
  return { cells, width: cols * PITCH - CELL_GAP, top: (BAR_H - (rows * PITCH - CELL_GAP)) / 2 };
});
/** The pieces fall first, the lowest bar's leading, then every bar grows from where they landed. */
const DROP_STAGGER_MS = 120;
const DROP_MS = 520;
const GROW_AT_MS = (PIECES.length - 1) * DROP_STAGGER_MS + DROP_MS;
const FINISHED = GROW_AT_MS + RACE_MS;
const COUNT_END_MS = (STAT_STEP + STATS.length - 1) * STEP_MS + COUNT_MS;

const clamp = (x: number) => Math.min(1, Math.max(0, x));

/** Calls `frame` with the elapsed time until `total`. Returns the cancel. */
function run(total: number, frame: (elapsed: number) => void) {
  let id = 0;
  let start: number | undefined;
  const tick = (now: number) => {
    start ??= now;
    const elapsed = Math.min(now - start, total);
    frame(elapsed);
    if (elapsed < total) id = requestAnimationFrame(tick);
  };
  id = requestAnimationFrame(tick);
  return () => cancelAnimationFrame(id);
}

export function ConceptBenchmark() {
  // The server renders the final results, so they stay readable if nothing below ever runs.
  const [phase, setPhase] = useState<"static" | "armed" | "in">("static");
  const [clock, setClock] = useState(COUNT_END_MS); // drives the three stats
  const [timeline, setTimeline] = useState(FINISHED); // ms into the race: every piece, bar and number comes from it
  const [falls, setFalls] = useState<number[]>([]); // how far above its bar each piece starts, in px
  const section = useRef<HTMLElement>(null);
  const bars = useRef<HTMLDListElement>(null);
  const stopRace = useRef<() => void>(undefined);
  const raced = useRef(false); // a replay counts: the automatic start must not restart it

  const startRace = useCallback((delay = 0) => {
    raced.current = true;
    stopRace.current?.();
    // Side by side, the pieces come from the section above; stacked, only from just over the chart, not across the numbers.
    const list = bars.current;
    const source = window.innerWidth > 960 ? section.current : list?.parentElement;
    if (list && source) {
      const top = source.getBoundingClientRect().top - (window.innerWidth > 960 ? 0 : 40);
      setFalls([...list.querySelectorAll(".concept-bench-bar")].map((el) => el.getBoundingClientRect().top - top));
    }
    setTimeline(0);
    stopRace.current = run(delay + FINISHED, (elapsed) => setTimeline(Math.max(0, elapsed - delay)));
  }, []);

  useEffect(() => {
    if (!("IntersectionObserver" in window) || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let stopCount: (() => void) | undefined;
    let sectionSeen = false;
    let barsSeen = false;
    let observer: IntersectionObserver | undefined;
    raced.current = false;

    const arm = requestAnimationFrame(() => {
      setPhase("armed");
      setClock(0);
      setTimeline(0);
      observer = new IntersectionObserver(
        (entries) => {
          for (const entry of entries) {
            // A share of the element, or half the screen for one too tall to ever reach that share.
            const share = entry.target === section.current ? 0.25 : 0.8;
            const tall = entry.intersectionRect.height >= window.innerHeight / 2;
            if (!entry.isIntersecting || (entry.intersectionRatio < share && !tall)) continue;
            observer?.unobserve(entry.target);
            if (entry.target === section.current) {
              sectionSeen = true;
              setPhase("in");
              stopCount = run(COUNT_END_MS, setClock);
            } else barsSeen = true;
          }
          // The bars can still be below the fold when the section starts: the race waits for them.
          if (sectionSeen && barsSeen) {
            observer?.disconnect();
            if (!raced.current) startRace(BARS_STEP * STEP_MS);
          }
        },
        { threshold: Array.from({ length: 21 }, (_, i) => i / 20) },
      );
      if (section.current) observer.observe(section.current);
      if (bars.current) observer.observe(bars.current);
    });

    return () => {
      cancelAnimationFrame(arm);
      observer?.disconnect();
      stopCount?.();
      stopRace.current?.();
    };
  }, [startRace]);

  const step = (n: number) => ({ "--delay": `${n * STEP_MS}ms` }) as React.CSSProperties;
  const finished = timeline >= FINISHED;
  const t = clamp((timeline - GROW_AT_MS) / RACE_MS);
  // Eases away from the landing and into the finish.
  const race = finished ? AXIS : Math.round(AXIS * (t * t * (3 - 2 * t)) * 100) / 100;

  const bar = (index: number, kind: "serial" | "ours", name: string, target: number, hint: string) => {
    const current = Math.min(race, target);
    const piece = PIECES[index];
    const fall = clamp((timeline - (PIECES.length - 1 - index) * DROP_STAGGER_MS) / DROP_MS);
    const lift = (1 - fall) ** 3 * (falls[index] ?? 0);
    return (
      // Never shorter than its own piece, which is what has landed before the bar starts to grow.
      <span className={`concept-bench-bar ${kind}`} style={{ width: `max(${piece.width}px, ${(current / AXIS) * 100}%)`, height: BAR_H, "--piece": `${piece.width}px` } as React.CSSProperties} title={hint}>
        <span className="sr-only">{`${name}: ${target.toFixed(2)}×`}</span>
        <i />
        <b aria-hidden="true"><BlockNumber size="small" value={`${current.toFixed(2)}×`} /></b>
        <svg width={piece.width} height={BAR_H} viewBox={`0 0 ${piece.width} ${BAR_H}`} shapeRendering="crispEdges" fill="currentColor" aria-hidden="true" style={{ transform: `translateY(${-lift}px)`, opacity: Math.min(1, fall * 4) }}>
          {piece.cells.map(([x, y]) => (
            <rect key={`${x}-${y}`} x={x * PITCH} y={piece.top + y * PITCH} width={PITCH - CELL_GAP} height={PITCH - CELL_GAP} />
          ))}
        </svg>
      </span>
    );
  };

  const stat = (i: number) => {
    const { value, decimals, prefix, suffix, label, note } = STATS[i];
    const t = clamp((clock - (STAT_STEP + i) * STEP_MS) / COUNT_MS);
    const current = (value * (1 - (1 - t) ** 3)).toFixed(decimals);
    return (
      <div className={`concept-bench-stat reveal${i ? "" : " lead"}`} style={step(STAT_STEP + i)}>
        <strong>
          <span className="sr-only">{`${prefix}${value.toFixed(decimals)}${suffix}`}</span>
          <BlockNumber size={i ? "medium" : "large"} value={`${Number(current) ? prefix : ""}${current}${suffix}`} />
        </strong>
        <span>{label}</span>
        <small>{note}</small>
      </div>
    );
  };

  return (
    <section ref={section} className="concept-bench" id="concept-benchmark" data-phase={phase}>
      <div className="wrap">
        <div className="concept-bench-columns">
          <div>
            <h2 className="reveal" style={step(0)}>Same model. Better performance.</h2>
            {stat(0)}
            <div className="concept-bench-minor">
              {stat(1)}
              {stat(2)}
            </div>
          </div>

          <div className="concept-bench-main">
            <div className="concept-bench-chart reveal" style={step(CHART_STEP)}>
              <BlockField />
              <div className="concept-bench-head">
                <h3>Multi-concept labeling throughput</h3>
                <button type="button" className="concept-bench-replay" onClick={() => startRace()}>
                  <svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true">
                    <path d="M3 8a5 5 0 1 0 1.6-3.7M4.5 1.5v3h3" />
                  </svg>
                  Replay
                </button>
              </div>
              <div className="concept-bench-legend" aria-hidden="true">
                <span className="serial">SAM 3 serial</span>
                <span className="ours">spyglass</span>
              </div>
              <dl ref={bars} className="reveal" style={step(BARS_STEP)}>
                {BANDS.map((band, row) => (
                  <div key={band.concepts}>
                    <dt>{band.concepts}</dt>
                    <dd>
                      {bar(row * 2, "serial", "SAM 3 serial", band.serial, `${band.images} images · mean inference ${band.serialMs} ms per frame`)}
                      {bar(row * 2 + 1, "ours", "spyglass", band.spyglass, `${band.images} images · mean inference ${band.spyglassMs} ms per frame`)}
                    </dd>
                  </div>
                ))}
              </dl>
              <p className={`concept-bench-gain${finished ? " shown" : ""}`}>
                <span className="sr-only">+33%</span>
                <BlockNumber size="small" value="+33%" /> throughput
              </p>
            </div>
          </div>
        </div>

        <div className="concept-bench-method reveal" style={step(NOTE_STEP)}>
          <p className="concept-bench-note">
            300 independent COCO images. NVIDIA L4. Same SAM 3 weights. Quality within pre-declared margins.
          </p>
          <Link className="concept-bench-link" href="/docs/benchmarks">
            View methodology and results →
          </Link>
        </div>
      </div>
      <TetrisPile />
    </section>
  );
}
