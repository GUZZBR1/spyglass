"use client";

import { useEffect, useRef } from "react";
import { NAVY, noise, PALE, piece, runScene, SHAPES } from "./pixels";

const CAPTIONS = [
  "Frames ingested.",
  "Duplicates discarded.",
  "Objects segmented.",
  "Labels reviewed.",
  "Dataset exported.",
];

function streaks(ctx: CanvasRenderingContext2D, w: number, from: number, to: number, ms: number, count: number) {
  for (let i = 0; i < count; i++) {
    const x = ((noise(i + 7) * (w + 200) + ms * 0.004 * (1 + noise(i + 3))) % (w + 200)) - 140;
    ctx.fillStyle = `rgba(223,228,247,${0.12 + noise(i + 11) * 0.45})`;
    ctx.fillRect(Math.round(x), Math.round((from + noise(i + 5) * (to - from)) / 4) * 4, 16 + noise(i) * 90, 4);
  }
}

/** The hero landscape. Where the reference floats boats, Spyglass floats falling pieces. */
export function HeroScene() {
  const ref = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = ref.current;
    if (!canvas) return;
    return runScene(canvas, (ctx, w, h, ms) => {
      const horizon = h - 250;
      ctx.fillStyle = "#263fa9";
      ctx.fillRect(0, 0, w, h);
      const bands = ["#2b45ad", "#3650b1", "#4a62ba", "#6279c2", "#8595cf", "#b4beE4", "#e8ebf9"];
      bands.forEach((color, i) => {
        ctx.fillStyle = color;
        for (let x = 0; x < w; x += 8) {
          const glow = Math.max(0, 1 - Math.abs(x - w * 0.76) / (w * 0.55));
          const top = horizon * (0.5 + i * 0.07) + (1 - glow) * 80 + Math.floor(noise(x + i * 91) * 4) * 4;
          if (top >= horizon) continue;
          ctx.fillRect(x, top, 8, horizon - top);
          // Checkerboard rows above each band soften the step, as dithering does.
          for (let row = 1; row <= 3; row++)
            for (let px = (row % 2) * 4; px < 8; px += 8) ctx.fillRect(x + px, top - row * 8 + (row - 1) * 4, 4, 4);
        }
      });
      // Low sun and long clouds, on the bright side of the sky.
      const sun = w * 0.76;
      ctx.fillStyle = "#fff";
      for (let row = 0; row < 7; row++) {
        const half = 16 + row * 9;
        ctx.globalAlpha = 0.35 + row * 0.09;
        ctx.fillRect(Math.round((sun - half) / 4) * 4, horizon - 56 + row * 8, half * 2, 8);
      }
      ctx.globalAlpha = 1;
      for (let i = 0; i < 16; i++) {
        const x = ((noise(i + 40) * (w + 300) + ms * 0.006) % (w + 300)) - 200;
        const y = Math.round((horizon * (0.45 + noise(i + 60) * 0.42)) / 4) * 4;
        if (x < w * 0.45 && y < horizon * 0.7) continue;
        ctx.fillStyle = `rgba(232,235,249,${0.18 + noise(i + 80) * 0.4})`;
        ctx.fillRect(x, y, 70 + noise(i) * 120, 4);
        ctx.fillRect(x + 20, y + 4, 40 + noise(i + 1) * 80, 4);
      }
      streaks(ctx, w, horizon * 0.72, horizon - 12, ms, 40);
      ctx.fillStyle = "#5a70bd";
      ctx.fillRect(0, horizon, w, h - horizon);

      // Tree-like banks and small islands, each mirrored in the water.
      for (let x = 0; x < w; x += 8) {
        const edge = Math.max(0, 1 - Math.min(x, w - x) / Math.min(190, w * 0.22));
        const island = Math.max(0, 1 - Math.abs(x - w * 0.4) / 76, 1 - Math.abs(x - w * 0.72) / 44);
        const tree = edge * (60 + 56 * Math.abs(((x % 40) - 20) / 20)) + island * 24 + (edge || island ? noise(x) * 12 : 0);
        const height = Math.round(tree / 8) * 8;
        ctx.fillStyle = NAVY;
        ctx.fillRect(x, horizon - height + 8, 8, height);
        ctx.globalAlpha = 0.45;
        for (let y = 0; y < height; y += 8) ctx.fillRect(x + Math.round(Math.sin(y + ms / 700)) * 4, horizon + 8 + y, 8, 4);
        ctx.globalAlpha = 1;
      }
      streaks(ctx, w, horizon + 8, h - 50, ms * 2, 130);
      // The sun's broken reflection.
      ctx.fillStyle = "#fff";
      for (let y = horizon + 8; y < h - 44; y += 8) {
        const depth = (y - horizon) / (h - horizon);
        for (let i = 0; i < 3; i++) {
          const jitter = (noise(y + i * 13 + Math.floor(ms / 260)) - 0.5) * (40 + depth * 150);
          ctx.globalAlpha = 0.75 - depth * 0.55;
          ctx.fillRect(Math.round((sun + jitter) / 4) * 4, y, 8 + noise(y + i) * 20, 4);
        }
      }
      ctx.globalAlpha = 1;

      const float = (shape: (typeof SHAPES)[keyof typeof SHAPES], x: number, base: number, size: number) => {
        const rows = Math.max(...shape.map(([, y]) => y)) + 1;
        const cols = Math.max(...shape.map(([cx]) => cx)) + 1;
        piece(ctx, shape, x, base - rows * size, size, PALE);
        ctx.fillStyle = NAVY;
        ctx.fillRect(x - size / 2, base, (cols + 1) * size, Math.max(4, size / 2));
        ctx.globalAlpha = 0.28;
        piece(ctx, shape.map(([cx, cy]) => [cx, rows - 1 - cy] as const), x, base + size / 2 + 2, size, PALE);
        ctx.globalAlpha = 1;
      };
      const bob = (i: number) => Math.round(Math.sin(ms / 900 + i * 2)) * 3;
      // Sizes follow the reference's boats: one large, a few mid, small ones far away.
      if (w >= 600) {
        float(SHAPES.L, w * 0.24, horizon + 150 + bob(1), 18);
        float(SHAPES.S, w * 0.405, horizon + 112 + bob(2), 11);
        float(SHAPES.O, w * 0.9, horizon + 146 + bob(3), 15);
      }
      float(SHAPES.I, w * 0.31, horizon + 48 + bob(4), 7);

      const size = 26;
      const x = Math.min(w * 0.6, w - size * 4);
      const floor = horizon + 160;
      const t = (ms % 3600) / 3600;
      ctx.fillStyle = NAVY;
      ctx.fillRect(x - size * 0.75, floor, size * 4.5, 12);
      if (t < 0.85) {
        piece(ctx, [[0, 0], [2, 0]], x, floor - size, size, "#c3ccee");
        const fall = Math.floor(Math.min(1, t / 0.4) * 10) / 10;
        const turned = t < 0.22;
        piece(ctx, turned ? [[0, 0], [0, 1], [1, 1]] : SHAPES.T, x, floor - size * 2 - (1 - fall) * 200, size, "#fff");
      } else {
        const out = (t - 0.85) / 0.15;
        ctx.fillStyle = `rgba(255,255,255,${1 - out})`;
        for (let i = 0; i < 48; i++) {
          const dx = noise(i) * size * 3;
          ctx.fillRect(x + dx + (dx - size * 1.5) * out * 3, floor - noise(i + 4) * size * 2 - out * 20, 6, 6);
        }
      }
      if (t > 0.45) {
        ctx.fillStyle = "#fff";
        ctx.font = `15px ${getComputedStyle(canvas).fontFamily}`;
        ctx.textAlign = "center";
        const caption = CAPTIONS[Math.floor(ms / 3600) % CAPTIONS.length];
        ctx.fillText(caption, Math.min(x + size * 1.5, w - 130), floor + 36);
      }

      for (let row = 0; row < 5; row++) {
        ctx.fillStyle = `rgba(254,254,254,${(row + 1) / 5})`;
        for (let x2 = 0; x2 < w; x2 += 12) ctx.fillRect(x2, h - 40 + row * 8 - Math.floor(noise(x2 + row) * 2) * 8, 12, 8);
      }
      ctx.fillStyle = "#fefefe";
      ctx.fillRect(0, h - 8, w, 8);
    });
  }, []);

  return <canvas ref={ref} className="hero-scene" />;
}
