"use client";

import { useEffect, useRef, useState } from "react";
import { CASE, DATA } from "./evidence";
import { BLUE, noise, piece, reducedMotion, runScene, SHAPES } from "./pixels";

const ITEMS = [DATA[0], DATA[2], DATA[3], CASE[0]];
const CYCLE = 6000;

/** A piece falls, docks and bursts; a figure takes its place. The full list below stays static. */
export function EvidenceStage() {
  const ref = useRef<HTMLCanvasElement>(null);
  const [shown, setShown] = useState<number | null>(null);

  useEffect(() => {
    const canvas = ref.current;
    if (!canvas || reducedMotion()) return;
    return runScene(canvas, (ctx, w, h, ms) => {
      const t = ms % CYCLE;
      const index = Math.floor(ms / CYCLE) % ITEMS.length;
      setShown(t >= 1800 && t < CYCLE - 200 ? index : null);
      ctx.clearRect(0, 0, w, h);
      const size = 24;
      const x = Math.round(w / 2 - size * 1.5);
      const floor = Math.round(h / 2 + size);
      if (t < 1100) {
        const fall = Math.floor(Math.min(1, t / 900) * 12) / 12;
        piece(ctx, [[0, 0], [2, 0]], x, floor - size, size, "#8795d0");
        piece(ctx, SHAPES.T, x, floor - size * 2 - (1 - fall) * (floor - size * 2), size, BLUE);
      } else if (t < 1800) {
        const out = (t - 1100) / 700;
        ctx.fillStyle = BLUE;
        ctx.globalAlpha = 1 - out;
        for (let i = 0; i < 96; i++) {
          const side = i % 2 ? 1 : -1;
          const reach = noise(i) * (w / 2) * (1 - (1 - out) ** 3);
          ctx.fillRect(w / 2 + side * (noise(i + 1) * size + reach), floor - noise(i + 2) * size * 2 + (noise(i + 3) - 0.5) * out * 60, 6, 6);
        }
        ctx.globalAlpha = 1;
      }
    });
  }, []);

  const item = shown === null ? null : ITEMS[shown];
  return (
    <div className="stage">
      <canvas ref={ref} />
      {item && (
        <p>
          <strong>{item.figure}</strong>
          <span>{item.text}</span>
          <a href={item.url}>Source: {item.source}</a>
        </p>
      )}
    </div>
  );
}
