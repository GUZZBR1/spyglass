"use client";

import { useEffect, useRef } from "react";
import { BLUE, NAVY, noise, piece, runScene, SHAPES, type Shape } from "./pixels";

export type Step = "record" | "structure" | "review";

const PIECES: Record<Step, Shape> = { record: SHAPES.L, structure: SHAPES.I, review: SHAPES.T };

/** One step of the product as a small scene: the same water, one piece docking. */
export function FlowScene({ step }: { step: Step }) {
  const ref = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = ref.current;
    if (!canvas) return;
    return runScene(canvas, (ctx, w, h, ms) => {
      const horizon = Math.round(h * 0.62);
      ctx.fillStyle = BLUE;
      ctx.fillRect(0, 0, w, h);
      ["#3a53b4", "#5a70bd", "#8595cf", "#b4bee4"].forEach((color, i) => {
        ctx.fillStyle = color;
        for (let x = 0; x < w; x += 8) {
          const top = horizon - 64 + i * 16 + Math.floor(noise(x + i * 31) * 3) * 4;
          ctx.fillRect(x, top, 8, horizon - top);
        }
      });
      ctx.fillStyle = "#4a62ba";
      ctx.fillRect(0, horizon, w, h - horizon);
      for (let i = 0; i < 28; i++) {
        ctx.fillStyle = `rgba(223,228,247,${0.15 + noise(i + 3) * 0.4})`;
        ctx.fillRect((noise(i) * w + ms * 0.006) % w, horizon + 6 + Math.floor(noise(i + 9) * 18) * 4, 12 + noise(i + 5) * 40, 4);
      }

      const size = 20;
      const floor = horizon + 36;
      const cx = Math.round(w / 2);
      const t = (ms % 4200) / 4200;
      const fall = Math.floor(Math.min(1, t / 0.3) * 10) / 10;

      // Pier: the raft every step's piece docks on.
      ctx.fillStyle = NAVY;
      ctx.fillRect(cx - size * 4, floor, size * 8, 12);
      const shape = PIECES[step];
      const cols = Math.max(...shape.map(([x]) => x)) + 1;
      const rows = Math.max(...shape.map(([, y]) => y)) + 1;
      const x = cx - (cols * size) / 2;
      piece(ctx, shape, x, floor - rows * size - (1 - fall) * floor, size, "#fff");

      if (t < 0.35) return;
      const reveal = Math.min(1, (t - 0.35) / 0.3);
      if (step === "record") {
        // A film strip arriving.
        for (let i = 0; i < 6 * reveal; i++) {
          ctx.fillStyle = "#fff";
          ctx.fillRect(cx - 118 + i * 40, 24, 36, 26);
          ctx.fillStyle = NAVY;
          ctx.fillRect(cx - 112 + i * 40 + Math.floor(noise(i) * 3) * 4, 34, 12, 12);
        }
      } else if (step === "structure") {
        // Every other frame or so is discarded.
        for (let i = 0; i < 6 * reveal; i++) {
          const keep = i === 0 || i === 3 || i === 5;
          ctx.globalAlpha = keep ? 1 : 0.25;
          ctx.fillStyle = "#fff";
          ctx.fillRect(cx - 118 + i * 40, keep ? 20 : 30, 36, 26);
          ctx.globalAlpha = 1;
        }
      } else {
        // A mask proposed over an object, then accepted.
        ctx.fillStyle = "rgba(255,255,255,.35)";
        ctx.fillRect(cx - 28, 20, 56 * reveal, 36);
        ctx.strokeStyle = "#fff";
        ctx.lineWidth = 2;
        ctx.strokeRect(cx - 32, 16, 64, 44);
        ctx.fillStyle = "#fff";
        if (t > 0.75) for (const [px, py] of [[44, 34], [50, 40], [56, 34], [62, 28], [68, 22]]) ctx.fillRect(cx + px, py, 6, 6);
      }
    });
  }, [step]);

  return <canvas ref={ref} />;
}
