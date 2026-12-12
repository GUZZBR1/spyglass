"use client";

import { useEffect, useRef } from "react";
import { NAVY, noise, PALE, reducedMotion, runScene } from "./pixels";

/** A harbour frame that gets labelled, one object for each required field filled in. */
export function LabelScene({ done }: { done: number }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const since = useRef<number[]>([]);

  useEffect(() => {
    const canvas = ref.current;
    if (!canvas) return;
    since.current.length = Math.min(since.current.length, done);
    while (since.current.length < done) since.current.push(performance.now());

    return runScene(canvas, (ctx, w, h) => {
      const now = performance.now();
      // Drawn on a fixed 120 x 76 grid and scaled up, so the art keeps its proportions.
      const u = w / 120;
      const rect = (color: string, x: number, y: number, width: number, height: number) => {
        ctx.fillStyle = color;
        ctx.fillRect(Math.floor(x * u), Math.floor(y * (h / 76)), Math.ceil(width * u), Math.ceil(height * (h / 76)));
      };
      const horizon = 48;
      ["#1b2a6b", "#22347f", "#2b4096", "#3a51a8", "#5169bd", "#7f91cd", "#b4bee4"].forEach((color, i) => {
        const top = i === 0 ? 0 : 6 + i * 6;
        rect(color, 0, top, 120, horizon - top);
        if (i) for (let x = i % 2; x < 120; x += 2) rect(color, x, top - 1, 1, 1);
      });
      for (let i = 0; i < 22; i++) if (noise(i + Math.floor(now / 700)) > 0.2) rect(PALE, noise(i) * 120, noise(i + 50) * 22, 0.6, 0.6);
      // Sun sitting on the water.
      [6, 10, 13, 15].forEach((half, i) => rect("#eef1fb", 66 - half, horizon - 8 + i * 2, half * 2, 2));
      rect("#3a51a8", 0, horizon, 120, 28);
      for (let i = 0; i < 70; i++) {
        const x = (noise(i) * 140 + (now / 900) * (1 + noise(i + 2))) % 140;
        const y = horizon + 1 + Math.floor(noise(i + 8) * 27);
        rect(Math.abs(x - 10 - 66) < 12 ? "#dfe4f7" : "#6279c2", x - 10, y, 2 + noise(i + 3) * 7, 0.8);
      }

      // Lighthouse on its rock, with a turning lamp.
      [[4, 52, 30, 6], [8, 49, 22, 3], [12, 47, 14, 2]].forEach(([x, y, width, height]) => rect(NAVY, x, y, width, height));
      for (let row = 0; row < 6; row++) rect(row % 2 ? "#8595cf" : "#fff", 15 + (row < 3 ? 1 : 0), 17 + row * 5, row < 3 ? 6 : 8, 5);
      rect(NAVY, 13, 15, 12, 2);
      const lit = Math.floor(now / 900) % 2 === 0;
      rect(lit ? "#fff" : "#b4bee4", 16, 11, 6, 4);
      rect(NAVY, 15, 9, 8, 2);
      if (lit) [0.3, 0.18, 0.08].forEach((a, i) => rect(`rgba(255,255,255,${a})`, 22 + i * 10, 12 - i, 10, 2 + i * 2));

      // Sailing boat.
      const bob = Math.sin(now / 800);
      for (let row = 0; row < 14; row++) rect("#fff", 82 - row * 0.7, 40 + row + bob, row * 0.7 + 1, 1);
      for (let row = 3; row < 14; row++) rect("#b4bee4", 85, 40 + row + bob, row * 0.55, 1);
      rect(NAVY, 71, 55 + bob, 26, 3);
      rect(NAVY, 74, 58 + bob, 20, 2);

      // Gull.
      const gy = 20 + Math.sin(now / 600) * 2;
      const wing = Math.floor(now / 350) % 2 ? -2 : 1;
      rect("#fff", 98, gy, 4, 2);
      rect("#fff", 94, gy + wing, 4, 1.4);
      rect("#fff", 102, gy + wing, 4, 1.4);

      const boxes = [
        { label: "lighthouse", x: 10, y: 7, width: 18, height: 42 },
        { label: "boat", x: 69, y: 37 + bob, width: 30, height: 25 },
        { label: "bird", x: 91, y: gy - 5, width: 18, height: 11 },
      ];
      const sy = h / 76;
      ctx.font = `13px ${getComputedStyle(canvas).fontFamily}`;
      ctx.textBaseline = "middle";
      boxes.forEach((box, i) => {
        if (i >= done) return;
        const grow = reducedMotion() ? 1 : Math.min(1, (now - since.current[i]) / 350);
        const [x, y, width, height] = [box.x * u, box.y * sy, box.width * u * grow, box.height * sy * grow];
        ctx.fillStyle = "rgba(255,255,255,0.14)";
        ctx.fillRect(x, y, width, height);
        ctx.strokeStyle = "#fff";
        ctx.lineWidth = 2;
        ctx.strokeRect(x, y, width, height);
        if (grow < 1) return;
        ctx.fillStyle = "#fff";
        ctx.fillRect(x - 1, y - 18, ctx.measureText(box.label).width + 12, 18);
        ctx.fillStyle = "#263fa9";
        ctx.fillText(box.label, x + 5, y - 9);
      });

      // Viewfinder corners.
      for (const [x, y, dx, dy] of [[2, 2, 1, 1], [118, 2, -1, 1], [2, 74, 1, -1], [118, 74, -1, -1]]) {
        rect("#fff", Math.min(x, x + dx * 6), y - 0.4, 6, 0.8);
        rect("#fff", x - 0.4, Math.min(y, y + dy * 6), 0.8, 6);
      }
    });
  }, [done]);

  return <canvas ref={ref} className="label-scene" aria-hidden="true" />;
}
