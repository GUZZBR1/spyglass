"use client";

import { useEffect, useRef, useState } from "react";

/** The finished pile on a 38 × 4 grid, no holes: a tone, then its cells as "column,row" from the top.
 *  Listed in falling order, so every piece lands on ones already there. */
const PIECES: [number, string][] = [
  [0, "0,3 1,3 2,3 3,3"],
  [2, "4,3 5,3 6,3 7,3"],
  [3, "8,3 9,3 10,3 11,3"],
  [1, "11,2 12,3 12,2 12,1"],
  [0, "13,3 13,2 14,3 15,3"],
  [1, "16,3 17,3 18,3 19,3"],
  [2, "20,3 20,2 21,3 22,3"],
  [3, "23,3 24,3 24,2 25,3"],
  [1, "26,3 27,3 28,3 29,3"],
  [3, "28,2 29,2 30,3 30,2"],
  [0, "31,3 32,3 33,3 34,3"],
  [2, "35,3 35,2 36,3 37,3"],
  [1, "2,2 3,2 4,2 5,2"],
  [0, "5,1 6,2 6,1 7,2"],
  [2, "8,2 9,2 9,1 10,2"],
  [3, "14,2 15,2 16,2 17,2"],
  [2, "17,1 18,2 18,1 18,0"],
  [3, "19,2 19,1 19,0 20,1"],
  [1, "21,2 21,1 22,2 23,2"],
  [0, "25,2 26,2 26,1 26,0"],
  [2, "27,2 27,1 27,0 28,1"],
  [1, "31,2 31,1 32,2 32,1"],
  [3, "10,1 10,0 11,1 11,0"],
];

/** Tetrominoes that stack up on the floor the next section makes. Decoration only, and it plays once. */
export function TetrisPile() {
  const pile = useRef<HTMLDivElement>(null);
  // Without JavaScript, or with reduced motion, it is simply there.
  const [state, setState] = useState<"static" | "waiting" | "falling">("static");

  useEffect(() => {
    if (!("IntersectionObserver" in window) || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let observer: IntersectionObserver | undefined;
    const raf = requestAnimationFrame(() => {
      setState("waiting");
      // Waits for the floor itself to be on screen, so the fall is not spent unseen.
      observer = new IntersectionObserver(([entry]) => {
        // isIntersecting is true from the first pixel; the ratio allows for fractional-pixel rounding.
        if (entry.intersectionRatio < 0.99) return;
        setState("falling");
        observer!.disconnect();
      }, { threshold: [0.99, 1] });
      observer.observe(pile.current!);
    });
    return () => {
      cancelAnimationFrame(raf);
      observer?.disconnect();
    };
  }, []);

  return (
    <div className={`pile ${state}`} ref={pile} aria-hidden="true">
      {PIECES.map(([tone, cells], index) => (
        <span key={cells} className={`pile-piece tone-${tone}`} style={{ "--i": index } as React.CSSProperties}>
          {cells.split(" ").map((cell) => {
            const [x, y] = cell.split(",");
            return <i key={cell} style={{ "--x": x, "--y": y } as React.CSSProperties} />;
          })}
        </span>
      ))}
    </div>
  );
}
