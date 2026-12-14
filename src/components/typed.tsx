"use client";

import { useEffect, useRef, useState, useSyncExternalStore } from "react";

/** "pending" until the browser says whether to animate; "static" shows everything. */
export type TypingState = "pending" | "static" | "armed" | "seen";

/** The pace of the dataset section's command; longer text speeds up to stay under MAX_MS. */
export const TYPE_MS = 32;
const MAX_MS = 2400;

const subscribe = () => () => {};

/** Arms the text off screen and marks it seen, once, when it scrolls into view. */
function useSeen(ref: React.RefObject<HTMLElement | null>, enabled: boolean) {
  const [state, setState] = useState<TypingState>("pending");
  useEffect(() => {
    if (!enabled) return;
    let observer: IntersectionObserver | undefined;
    const arm = requestAnimationFrame(() => {
      if (!("IntersectionObserver" in window) || matchMedia("(prefers-reduced-motion: reduce)").matches) return setState("static");
      setState("armed");
      observer = new IntersectionObserver(
        ([entry]) => {
          const enough = entry.intersectionRatio >= 0.6 || entry.intersectionRect.height >= window.innerHeight / 2;
          if (!entry.isIntersecting || !enough) return;
          observer?.disconnect();
          setState("seen");
        },
        { threshold: Array.from({ length: 21 }, (_, i) => i / 20) },
      );
      if (ref.current) observer.observe(ref.current);
    });
    return () => {
      cancelAnimationFrame(arm);
      observer?.disconnect();
    };
  }, [ref, enabled]);
  return state;
}

/**
 * Types `text` like a terminal. The untyped rest stays in the layout, invisible, so nothing around it moves.
 * A new `replayKey` types again; a new `text` under the same key (a slider) shows at once, or carries on
 * from the same character. `state` lets a section decide when to start instead of the text's own visibility.
 */
export function Typed({ text, replayKey = "", delay = 0, state }: { text: string; replayKey?: string; delay?: number; state?: TypingState }) {
  const ref = useRef<HTMLSpanElement>(null);
  const own = useSeen(ref, state === undefined);
  const mode = state ?? own;
  const [progress, setProgress] = useState({ key: replayKey, count: 0 });
  const full = useRef(text);
  useEffect(() => {
    full.current = text;
  }, [text]);
  const mounted = useSyncExternalStore(subscribe, () => true, () => false);

  useEffect(() => {
    if (mode !== "seen") return;
    let frame = 0;
    let start: number | undefined;
    const tick = (now: number) => {
      // The opening animation covers the page on a first visit: wait for it.
      if (document.documentElement.dataset.intro && document.querySelector("canvas.opening")) {
        frame = requestAnimationFrame(tick);
        return;
      }
      start ??= now;
      const value = full.current;
      let count = Math.max(0, Math.floor((now - start - delay) / Math.min(TYPE_MS, MAX_MS / value.length)));
      // Indentation appears with its line break, as a terminal would show it.
      if (value[count - 1] === "\n") while (value[count] === " ") count++;
      const done = count >= value.length;
      setProgress({ key: replayKey, count: done ? Infinity : count });
      if (!done) frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [mode, replayKey, delay]);

  const count = mode === "armed" ? 0 : mode !== "seen" ? Infinity : progress.key === replayKey ? progress.count : 0;
  return (
    <span ref={ref} className={mode === "pending" && (state === undefined || !mounted) ? "typed hold" : "typed"}>
      {count >= text.length ? (
        text
      ) : (
        <>
          <span className="sr-only">{text}</span>
          <span aria-hidden="true">
            {text.slice(0, count)}
            <i className="caret" />
            <span className="typed-rest">{text.slice(count)}</span>
          </span>
        </>
      )}
    </span>
  );
}
