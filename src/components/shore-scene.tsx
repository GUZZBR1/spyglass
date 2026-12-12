"use client";

import { useEffect, useRef } from "react";
import { NAVY, noise, PALE, runScene } from "./pixels";

/** Closes the page: a lookout on a headland picks one frame out of the ones adrift. */
export function ShoreScene() {
  const ref = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = ref.current;
    if (!canvas) return;
    return runScene(canvas, (ctx, w, h, ms) => {
      const horizon = Math.round((h * 0.66) / 4) * 4;
      const rect = (color: string, x: number, y: number, width: number, height: number) => {
        ctx.fillStyle = color;
        ctx.fillRect(Math.round(x), Math.round(y), Math.round(width), Math.round(height));
      };
      ctx.clearRect(0, 0, w, h);

      // Dusk settles in dithered steps toward the horizon.
      ["#253ca2", "#233897", "#20338a"].forEach((color, i) => {
        const top = horizon - 120 + i * 40;
        for (let x = 0; x < w; x += 8) rect(color, x, top - 4, 4, 4);
        rect(color, 0, top, w, horizon - top);
      });

      // Moon, with a stepped halo.
      const moon = Math.round((w * 0.8) / 4) * 4;
      const sky = horizon - 92;
      for (const [r, alpha] of [[44, 0.08], [30, 0.14], [18, 0.3]]) {
        ctx.globalAlpha = alpha;
        rect(PALE, moon - r, sky - r + 12, r * 2, r * 2 - 24);
        rect(PALE, moon - r + 12, sky - r, r * 2 - 24, r * 2);
      }
      ctx.globalAlpha = 1;
      rect("#fff", moon - 10, sky - 10, 20, 20);

      rect("#1e3180", 0, horizon, w, h - horizon);
      for (let i = 0; i < 110; i++) {
        const x = ((noise(i + 2) * (w + 160) + ms * 0.005 * (1 + noise(i))) % (w + 160)) - 100;
        const y = horizon + Math.floor((noise(i + 9) * (h - horizon)) / 4) * 4;
        rect(`rgba(149,160,208,${0.1 + noise(i + 4) * 0.3})`, x, y, 12 + noise(i + 6) * 60, 4);
      }
      for (let y = horizon + 4; y < h; y += 8) {
        const jitter = (noise(y + Math.floor(ms / 300)) - 0.5) * 60;
        rect("rgba(255,255,255,0.45)", moon + jitter - 10, y, 14 + noise(y) * 16, 4);
      }

      // Headland, stepping down to the water.
      const reach = Math.min(300, w * 0.42);
      for (let x = 0; x < reach; x += 8) {
        const height = Math.round((72 * Math.min(1, (1 - x / reach) * 1.8) + noise(x) * 8) / 8) * 8;
        rect(NAVY, x, horizon - height, 8, height + 16);
      }

      // The lookout and the spyglass.
      const px = Math.round(reach * 0.34);
      const py = horizon - 72;
      rect("#0f1a4a", px, py - 28, 12, 20); // body
      rect("#0f1a4a", px, py - 8, 4, 12);
      rect("#0f1a4a", px + 8, py - 8, 4, 12);
      rect("#0f1a4a", px + 2, py - 40, 10, 10); // head
      rect(PALE, px + 12, py - 38, 14, 6);
      rect("#fff", px + 26, py - 40, 8, 10);

      // Frames adrift. The one under the box changes every few seconds.
      const count = w < 600 ? 2 : 5;
      const chosen = Math.floor(ms / 2800) % count;
      for (let i = 0; i < count; i++) {
        const x = reach + 30 + (i * (w - reach - 90)) / count + (w < 600 ? 0 : noise(i + 20) * 20);
        const y = horizon + 8 + noise(i + 30) * 24 + Math.round(Math.sin(ms / 900 + i * 2)) * 3;
        rect(i === chosen ? "#fff" : "#8595cf", x, y, 40, 28);
        rect("#263fa9", x + 4, y + 4, 32, 20);
        rect(i === chosen ? PALE : "#6279c2", x + 8 + noise(i) * 14, y + 12, 10, 12);
        rect(NAVY, x - 6, y + 28, 52, 6);
        if (i !== chosen) continue;
        ctx.strokeStyle = "#fff";
        ctx.lineWidth = 2;
        ctx.setLineDash([6, 4]);
        ctx.strokeRect(x - 9, y - 9, 58, 46);
        ctx.setLineDash([]);
      }
    });
  }, []);

  return <canvas ref={ref} className="shore-scene" aria-hidden="true" />;
}
