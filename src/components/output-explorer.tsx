"use client";

import { useEffect, useRef, useState } from "react";
import { Typed, TYPE_MS } from "@/components/typed";

// The layout engine/spyglass_engine/pipeline.py writes; "dataset/" is the CLI's default --output.
const FORMATS = [
  { id: "coco", name: "COCO", note: "One annotations file with boxes and masks. The default.", tree: ["images/", "annotations.json"] },
  { id: "yolo", name: "YOLO", note: "Detection labels, one text file per image.", tree: ["images/", "labels/", "data.yaml"] },
  { id: "yolo-seg", name: "YOLO-seg", note: "Segmentation labels. One polygon per instance; disconnected parts are joined, holes filled (lossy, measured in the report).", tree: ["images/", "labels/", "data.yaml"] },
];
const ALWAYS = ["manifest.json", "report.json"];

const ROW_MS = 110;
/** On entry the command waits for the card to arrive; on a tab change it starts at once. */
const ENTRY_MS = 500;
const LEAVE_MS = 150;
const COPIED_MS = 2000;

function Icon({ children }: { children: React.ReactNode }) {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.25" aria-hidden="true">
      {children}
    </svg>
  );
}
const FOLDER = <path d="M1.5 3.5h4.5l1.5 2h7v7h-13z" />;
const FILE = <path d="M3.5 1.5h6l3 3v10h-9zM9.5 1.5v3h3" />;

function CopyCommand({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  useEffect(() => () => clearTimeout(timer.current), []);

  const copy = () =>
    navigator.clipboard.writeText(text).then(() => {
      setCopied(true);
      clearTimeout(timer.current);
      timer.current = setTimeout(() => setCopied(false), COPIED_MS);
    });

  return (
    <button type="button" className="output-copy" onClick={copy} aria-label={`Copy ${text}`} title={copied ? "Copied" : "Copy"}>
      <Icon>{copied ? <path d="M3 8.5l3.5 3.5L13 4.5" /> : <path d="M5.5 5.5h8v8h-8zM2.5 10.5v-8h8" />}</Icon>
      <span className="sr-only" role="status">{copied ? "Copied" : ""}</span>
    </button>
  );
}

export function OutputExplorer() {
  const [selected, setSelected] = useState(FORMATS[0]); // the tab
  const [shown, setShown] = useState(FORMATS[0]); // the content, one short fade behind
  const [switched, setSwitched] = useState(false);
  // The server renders everything visible, so it stays readable if nothing below ever runs.
  const [phase, setPhase] = useState<"static" | "armed" | "in">("static");
  const section = useRef<HTMLElement>(null);

  useEffect(() => {
    if (!("IntersectionObserver" in window) || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let observer: IntersectionObserver | undefined;
    const arm = requestAnimationFrame(() => {
      setPhase("armed");
      observer = new IntersectionObserver(
        ([entry]) => {
          // A quarter of the section, or half the screen for one too tall to ever reach that.
          const enough = entry.intersectionRatio >= 0.25 || entry.intersectionRect.height >= window.innerHeight / 2;
          if (!entry.isIntersecting || !enough) return;
          observer?.disconnect();
          setPhase("in");
        },
        { threshold: Array.from({ length: 21 }, (_, i) => i / 20) },
      );
      if (section.current) observer.observe(section.current);
    });
    return () => {
      cancelAnimationFrame(arm);
      observer?.disconnect();
    };
  }, []);

  // A newer choice clears the pending one, so only the last tab picked is ever shown.
  useEffect(() => {
    if (selected === shown) return;
    const wait = matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : LEAVE_MS;
    const id = setTimeout(() => {
      setShown(selected);
      setSwitched(true);
    }, wait);
    return () => clearTimeout(id);
  }, [selected, shown]);

  const command = `--format ${shown.id}`;
  const typed = (switched ? 0 : ENTRY_MS) + command.length * TYPE_MS;
  const files = [...shown.tree, ...ALWAYS];
  const vars = (values: Record<string, string | number>) => values as React.CSSProperties;
  const leaving = selected === shown ? "" : " leaving";

  return (
    <section ref={section} className="wrap output" id="output" data-phase={phase}>
      <div>
        <h2 className="reveal" style={vars({ "--delay": "0ms" })}>A dataset, ready to check</h2>
        <p className="reveal" style={vars({ "--delay": "120ms" })}>Pick the format your training code reads. Every run also records where each image came from and what went wrong.</p>
      </div>
      <div className="terminal reveal" style={vars({ "--delay": "240ms" })}>
        <div className="tabs" role="group" aria-label="Output format">
          <span className="tabs-indicator" aria-hidden="true" style={{ transform: `translateX(${FORMATS.indexOf(selected) * 100}%)` }} />
          {FORMATS.map((item) => (
            <button key={item.id} type="button" aria-pressed={item === selected} onClick={() => setSelected(item)}>
              {item.name}
            </button>
          ))}
        </div>
        <div className="terminal-command">
          <span className={`output-command${leaving}`}>
            <code>
              <Typed text={command} replayKey={shown.id} delay={switched ? 0 : ENTRY_MS} state={phase === "in" ? "seen" : phase} />
            </code>
          </span>
          <CopyCommand key={selected.id} text={`--format ${selected.id}`} />
        </div>
        <div className="screen" aria-live="polite">
          <div key={shown.id} className={`output-body${leaving}`}>
            <p className="tree-root" style={vars({ "--start": `${typed}ms` })}>
              <Icon>{FOLDER}</Icon>
              dataset/
            </p>
            <ul className="tree">
              {files.map((file, i) => (
                <li key={file} style={vars({ "--start": `${typed + (i + 1) * ROW_MS}ms` })}>
                  <Icon>{file.endsWith("/") ? FOLDER : FILE}</Icon>
                  {file}
                </li>
              ))}
            </ul>
          </div>
          {/* Every note takes the same cell, so the tallest sets the height for all three. */}
          <div className="output-notes">
            {FORMATS.map((item) => (
              <p
                key={`${item.id}-${item === shown}`}
                className={item === shown ? `current${leaving}` : undefined}
                style={vars({ "--start": `${typed + (files.length + 1) * ROW_MS}ms` })}
              >
                {item.note}
              </p>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}
