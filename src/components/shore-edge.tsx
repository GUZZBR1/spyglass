"use client";

import { useEffect, useRef } from "react";

/** The sky's own pixel size. */
const CELL = 4;
const HEIGHT = 32;
/** The flat indigo of the section above, the faint light on the water line, and the shade under it. */
const ABOVE = "#3F3DA1";
const CREST = "#4744AD";
const SHADE = "#37349A";

/** Where the upper colour ends at x: a long swell with a shorter one on it, so it never repeats evenly. */
const contour = (x: number) =>
  Math.round((17 + 4 * Math.sin((x / 340) * Math.PI * 2) + 2.5 * Math.sin((x / 137) * Math.PI * 2 + 1.7)) / CELL) * CELL;

/** The line between the section above and the closing scene, as a calm pixel sea. Static. */
export function ShoreEdge() {
  const ref = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = ref.current;
    const paint = canvas?.getContext("2d");
    if (!canvas || !paint) return;
    const draw = () => {
      canvas.width = canvas.clientWidth;
      canvas.height = HEIGHT;
      for (let x = 0; x < canvas.width; x += CELL) {
        const y = contour(x);
        // Covers the sky down to the water line, so no straight edge is left.
        paint.fillStyle = ABOVE;
        paint.fillRect(x, 0, CELL, y);
        paint.fillStyle = CREST;
        paint.fillRect(x, y, CELL, CELL);
        paint.fillStyle = SHADE;
        paint.fillRect(x, y + CELL, CELL, CELL);
        // Every other pixel under that, so the shade settles into the sky without fading.
        if ((x / CELL) % 2 === 0) paint.fillRect(x, y + CELL * 2, CELL, CELL);
      }
    };
    const resize = new ResizeObserver(draw);
    resize.observe(canvas);
    return () => resize.disconnect();
  }, []);

  return <canvas ref={ref} className="shore-edge" aria-hidden="true" />;
}
