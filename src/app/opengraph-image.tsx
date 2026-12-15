import { ImageResponse } from "next/og";

// Social card (og:image / twitter:image), generated at build time and served
// from this domain as a 1200x630 PNG. There is no static social asset in the
// repo, so the card is drawn from the landing identity itself: brand indigo
// (--brand), lilac logo mark (--lilac), the hero headline and the real
// product claim. No metrics, no invented claims. Metadata pointing here
// lives in layout.tsx; test/social-identity.test.mjs pins both sides.

export const alt = "spyglass: turn any video into a labeled dataset";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

// The spyglass symbol: four squares in an S (tetromino) shape, same geometry
// as src/components/logo-mark.tsx, scaled to 54px squares.
const SQUARES = [
  { left: 63, top: 0 },
  { left: 126, top: 0 },
  { left: 0, top: 63 },
  { left: 63, top: 63 },
];

export default function OpengraphImage() {
  return new ImageResponse(
    (
      <div
        style={{
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          width: 1200,
          height: 630,
          padding: 72,
          backgroundColor: "#3F3DA1",
          color: "#F5F4FF",
          fontFamily: "sans-serif",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 28 }}>
          <div style={{ display: "flex", position: "relative", width: 180, height: 117 }}>
            {SQUARES.map((square) => (
              <div
                key={`${square.left}-${square.top}`}
                style={{
                  position: "absolute",
                  left: square.left,
                  top: square.top,
                  width: 54,
                  height: 54,
                  backgroundColor: "#AFA6FC",
                }}
              />
            ))}
          </div>
          <div style={{ display: "flex", fontSize: 64, fontWeight: 500 }}>spyglass</div>
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 28 }}>
          <div style={{ display: "flex", fontSize: 84, fontWeight: 500, lineHeight: 1.1, maxWidth: 980 }}>
            Turn any video into a dataset.
          </div>
          <div style={{ display: "flex", fontSize: 34, lineHeight: 1.35, color: "#E9E5FD", maxWidth: 980 }}>
            Automatic labeling of images and video: boxes and masks in COCO and YOLO, from the command line. Private beta.
          </div>
        </div>
      </div>
    ),
    { ...size },
  );
}
