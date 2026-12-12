/** Small Canvas 2D helpers for the landing page's pixel scenes. Pieces are four square cells. */

export const BLUE = '#263fa9';
export const NAVY = '#1b2a6b';
export const PALE = '#dfe4f7';

export type Shape = readonly (readonly [number, number])[];

export const SHAPES: Record<'T' | 'L' | 'S' | 'I' | 'O', Shape> = {
  T: [
    [0, 0],
    [1, 0],
    [2, 0],
    [1, 1],
  ],
  L: [
    [0, 0],
    [0, 1],
    [0, 2],
    [1, 2],
  ],
  S: [
    [1, 0],
    [2, 0],
    [0, 1],
    [1, 1],
  ],
  I: [
    [0, 0],
    [1, 0],
    [2, 0],
    [3, 0],
  ],
  O: [
    [0, 0],
    [1, 0],
    [0, 1],
    [1, 1],
  ],
};

export function piece(ctx: CanvasRenderingContext2D, shape: Shape, x: number, y: number, size: number, color: string) {
  ctx.fillStyle = color;
  for (const [cx, cy] of shape) ctx.fillRect(Math.round(x + cx * size), Math.round(y + cy * size), size - 1, size - 1);
}

/** Deterministic noise, so every visit draws the same landscape. */
export function noise(n: number) {
  const value = Math.sin(n * 127.1 + 311.7) * 43758.5453;
  return value - Math.floor(value);
}

export const reducedMotion = () => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false;

/**
 * Sizes a canvas to its box and calls `draw` every frame while it is on screen.
 * With reduced motion it draws one settled frame and redraws only on resize.
 */
export function runScene(
  canvas: HTMLCanvasElement,
  draw: (ctx: CanvasRenderingContext2D, w: number, h: number, ms: number) => void,
) {
  const ctx = canvas.getContext('2d');
  if (!ctx) return () => {};
  const still = reducedMotion();
  let frame = 0;
  let start = 0;
  let visible = true;
  const paint = (ms: number) => {
    const w = canvas.clientWidth;
    const h = canvas.clientHeight;
    if (!w || !h) return;
    if (canvas.width !== w || canvas.height !== h) {
      canvas.width = w;
      canvas.height = h;
    }
    draw(ctx, w, h, ms);
  };
  const tick = (now: number) => {
    start ||= now;
    if (visible) paint(now - start);
    frame = requestAnimationFrame(tick);
  };
  const resized = () => paint(60_000);
  if (still) {
    resized();
    window.addEventListener('resize', resized);
  } else frame = requestAnimationFrame(tick);
  const observer =
    typeof IntersectionObserver === 'undefined'
      ? null
      : new IntersectionObserver(([entry]) => {
          visible = entry.isIntersecting;
        });
  observer?.observe(canvas);
  return () => {
    cancelAnimationFrame(frame);
    window.removeEventListener('resize', resized);
    observer?.disconnect();
  };
}
