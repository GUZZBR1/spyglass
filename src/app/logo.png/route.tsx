import { ImageResponse } from "next/og";

// Organization logo for the JSON-LD in page.tsx, generated at build time
// and served from this domain as a 512x512 PNG at /logo.png. A raster
// with explicit dimensions, not src/app/icon.svg: the SVG favicon has a
// 32x32 viewBox and no declared size, so rasterizers read it as 32x32,
// below the 112x112 minimum Google recommends for an organization logo
// (Search Central, Organization structured data). Same identity as the
// social card: brand indigo ground (--brand) with the lilac tetromino
// mark (--lilac), so it stays legible on a pure white background.
// test/social-identity.test.mjs pins the size and the JSON-LD pointer.

const LOGO_SIZE = { width: 512, height: 512 };

// The spyglass symbol: four squares in an S (tetromino) shape, same
// geometry as src/components/logo-mark.tsx (30x20 units, 9-unit squares
// on a 10.5-unit step), scaled by 14 and centered in the square canvas.
const SQUARES = [
  { left: 193, top: 120 },
  { left: 340, top: 120 },
  { left: 46, top: 267 },
  { left: 193, top: 267 },
];

export function GET() {
  return new ImageResponse(
    (
      <div
        style={{
          display: "flex",
          position: "relative",
          width: 512,
          height: 512,
          backgroundColor: "#3F3DA1",
        }}
      >
        {SQUARES.map((square) => (
          <div
            key={`${square.left}-${square.top}`}
            style={{
              position: "absolute",
              left: square.left,
              top: square.top,
              width: 126,
              height: 126,
              backgroundColor: "#AFA6FC",
            }}
          />
        ))}
      </div>
    ),
    { ...LOGO_SIZE },
  );
}
