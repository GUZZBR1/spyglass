/** A small bitmap drawn as SVG squares. "#" is a lit pixel, "+" a half-lit one and "o" a dim one. */
export function PixelIcon({ rows, size = 72 }: { rows: string[]; size?: number }) {
  return (
    <svg width={size} height={size} viewBox={`0 0 ${rows[0].length} ${rows.length}`} shapeRendering="crispEdges" aria-hidden="true">
      {rows.flatMap((row, y) =>
        [...row].map((cell, x) =>
          cell === "." ? null : <rect key={`${x}-${y}`} x={x} y={y} width="1" height="1" fill="currentColor" opacity={cell === "o" ? 0.28 : cell === "+" ? 0.55 : 1} />,
        ),
      )}
    </svg>
  );
}
