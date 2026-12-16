"""Benchmark YOLO-seg polygon conversion, complete and comparable.

Every variant pays the same complete conversion the pipeline pays per
frame: the sanitizer judging the exported polygon (one polygon()
call per detection) plus yolo_lines serialisation to label text.
Variants:

- current: largest external contour only (the pre-seam exporter,
  reimplemented here as the reference arm);
- seam: production export.polygon -- all representable parts joined
  with zero-width seams, raw contours, magnitude accounting;
- seam_approx0.5: seam over approxPolyDP(epsilon=0.5) contours.
  Benchmark-only future alternative, NOT enabled in production
  (decision 2026-12-16: recover information first, compress later).

Workload: synthetic 1280x720 frames, 5 objects per frame, cycling 20
deterministic templates mixing dense fragmented masks (desk-like,
5 large parts), holed masks, small objects and simple blobs.
Median of 3 rounds. CPU only, no GPU spend.

Also micro-benchmarks the nearest-vertex-pair search alternatives
(chunked NumPy brute force, cv2.BFMatcher as shipped, cv2 FLANN
approximate with its mismatch count against the exact optimum).

Usage: python benchmarks/yolo_seg_polygon_bench.py [frames]
Record results in benchmarks/results/ + latest.json.
"""
import json
import statistics
import sys
import time
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "engine"))
from spyglass_engine import export  # noqa: E402
from spyglass_engine.sanitize import Sanitizer  # noqa: E402

FRAMES = int(sys.argv[1]) if len(sys.argv) > 1 else 2000
W, H, OBJECTS = 1280, 720, 5
CLASSES = ["obj", "ring", "part"]


def blob(mask, cy, cx, ry, rx, rng):
    cv2.ellipse(mask, (cx, cy), (rx, ry), float(rng.uniform(0, 180)),
                0, 360, 1, -1)
    return mask


def templates(count=20):
    rng = np.random.default_rng(20261216)
    frames = []
    for t in range(count):
        detections = []
        # Dense fragmented instance: 5 large parts across the frame.
        mask = np.zeros((H, W), np.uint8)
        for k in range(5):
            blob(mask, 150 + 110 * k, 160 + 240 * k, 95, 105, rng)
        detections.append(mask)
        # Holed instance.
        mask = np.zeros((H, W), np.uint8)
        blob(mask, 360, 640, 260, 380, rng)
        blob(mask, 360, 640, 110, 170, rng)
        hole = np.zeros((H, W), np.uint8)
        blob(hole, 360, 640, 110, 170, rng)
        mask[hole > 0] = 0
        detections.append(mask)
        # Small objects, one with a small disconnected fragment.
        mask = np.zeros((H, W), np.uint8)
        blob(mask, 120, 1100, 28, 36, rng)
        mask[400:404, 900:904] = 1
        detections.append(mask)
        mask = np.zeros((H, W), np.uint8)
        blob(mask, 600, 200, 45, 60, rng)
        detections.append(mask)
        # Simple medium blob.
        mask = np.zeros((H, W), np.uint8)
        blob(mask, 300 + 10 * t, 500, 140, 200, rng)
        detections.append(mask)
        frames.append([
            {"class_id": j % len(CLASSES), "score": 0.9,
             "box": [0.0, 0.0, float(W), float(H)], "mask": m}
            for j, m in enumerate(detections)])
    return frames


def polygon_current(mask):
    """Pre-seam exporter: largest external contour only."""
    contours, _ = cv2.findContours(mask.astype(np.uint8), cv2.RETR_EXTERNAL,
                                   cv2.CHAIN_APPROX_SIMPLE)
    contours = [c for c in contours if len(c) >= 3]
    if not contours:
        return None, {}
    return max(contours, key=cv2.contourArea).reshape(-1).tolist(), {}


def polygon_approx(mask, epsilon=0.5):
    """Seam merge over simplified contours. Benchmark variant only."""
    mask = mask.astype(np.uint8)
    x0, y0, width, height = cv2.boundingRect(mask)
    if not width:
        return None, {}
    crop = mask[y0:y0 + height, x0:x0 + width]
    contours, hierarchy = cv2.findContours(crop, cv2.RETR_TREE,
                                           cv2.CHAIN_APPROX_SIMPLE)
    parents = hierarchy[0][:, 3] if hierarchy is not None else []
    segments = []
    for contour, parent in zip(contours, parents, strict=True):
        if parent != -1 or len(contour) < 3 or cv2.contourArea(contour) <= 0:
            continue
        approx = cv2.approxPolyDP(contour, epsilon, True).reshape(-1, 2)
        segments.append(approx if len(approx) >= 3
                        and cv2.contourArea(approx.reshape(-1, 1, 2)) > 0
                        else contour.reshape(-1, 2))
    if not segments:
        return None, {}
    segments.sort(key=lambda s: cv2.contourArea(s.reshape(-1, 1, 2)),
                  reverse=True)
    merged = export._merge_segments(segments) + np.array([x0, y0])
    return merged.reshape(-1).tolist(), {}


VARIANTS = {"current": polygon_current, "seam": export.polygon,
            "seam_approx0.5": polygon_approx}


def run_variant(name, polygon_fn, frames):
    """One complete-conversion pass over FRAMES frames; returns
    (seconds, label_bytes, added_px, removed_px)."""
    label_bytes = added = removed = 0
    started = time.monotonic()
    for i in range(FRAMES):
        detections = frames[i % len(frames)]
        sanitizer = Sanitizer(CLASSES)
        judge = (lambda mask: export.polygon(mask, accounting=False)) \
            if name == "seam" else polygon_fn
        kept, dropped = sanitizer.sanitize(
            detections, f"images/{i:06d}.jpg", W, H, "yolo-seg",
            polygon_fn=judge)
        assert dropped == 0 and len(kept) == OBJECTS
        # Serialise exactly as yolo_lines does, through the variant.
        for d in kept:
            points, conversion = polygon_fn(d["mask"])
            values = [min(1.0, max(0.0, v / (W if k % 2 == 0 else H)))
                      for k, v in enumerate(points)]
            line = " ".join([str(d["class_id"]),
                             *(f"{v:.6f}" for v in values)])
            label_bytes += len(line) + 1
            if name == "seam":
                added += conversion["added_pixels"]
                removed += conversion["removed_pixels"]
            else:
                ys, xs = np.nonzero(d["mask"])
                crop = d["mask"][ys.min():ys.max() + 1, xs.min():xs.max() + 1]
                raster = np.zeros(crop.shape, np.uint8)
                shifted = np.array(points, np.int32).reshape(-1, 2) \
                    - np.array([xs.min(), ys.min()])
                cv2.fillPoly(raster, [shifted.reshape(-1, 1, 2)], 1)
                added += int((raster & ~crop).sum())
                removed += int((crop & ~raster).sum())
    return time.monotonic() - started, label_bytes, added, removed


def nearest_pair_alternatives():
    cases = []
    for n, m in [(500, 400), (2000, 1500), (6000, 4000)]:
        def curve(count, cx, cy, r):
            t = np.linspace(0, 2 * np.pi, count, endpoint=False)
            rr = r * (1 + 0.15 * np.sin(7 * t))
            return np.stack([cx + rr * np.cos(t), cy + rr * np.sin(t)],
                            1).round().astype(np.int64)
        cases.append((curve(n, 400, 400, 300), curve(m, 1100, 500, 250)))

    def brute(accumulated, segment):
        best = None
        chunk = max(1, 2_000_000 // len(segment))
        for start in range(0, len(accumulated), chunk):
            d = ((accumulated[start:start + chunk, None, :]
                  - segment[None]) ** 2).sum(-1)
            i, j = np.unravel_index(np.argmin(d), d.shape)
            if best is None or d[i, j] < best[2]:
                best = (start + int(i), int(j), int(d[i, j]))
        return best

    def flann(accumulated, segment):
        index = cv2.flann_Index(accumulated.astype(np.float32),
                                dict(algorithm=1, trees=4))
        indices, distances = index.knnSearch(segment.astype(np.float32), 1,
                                             params=dict(checks=32))
        j = int(np.argmin(distances))
        i = int(indices[j, 0])
        return i, j, int(((accumulated[i] - segment[j]) ** 2).sum())

    def shipped(accumulated, segment):
        i, j = export._nearest_pair(accumulated, segment)
        return i, j, int(((accumulated[i] - segment[j]) ** 2).sum())

    out = {}
    for name, fn in (("brute_chunked", brute),
                     ("bfmatcher_shipped", shipped),
                     ("flann_approx", flann)):
        runs, mismatches = [], 0
        for accumulated, segment in cases:
            optimal = brute(accumulated, segment)[2]
            started = time.monotonic()
            for _ in range(5):
                result = fn(accumulated, segment)
            runs.append((time.monotonic() - started) / 5)
            mismatches += result[2] != optimal
        out[name] = {"median_ms_per_case": [round(r * 1000, 2) for r in runs],
                     "distance_mismatches_vs_exact": mismatches}
    return out


def main():
    frames = templates()
    for name, polygon_fn in VARIANTS.items():
        rounds = [run_variant(name, polygon_fn, frames) for _ in range(3)]
        seconds = [r[0] for r in rounds]
        print(json.dumps({
            "variant": name, "frames": FRAMES, "objects_per_frame": OBJECTS,
            "complete_conversion_runs_seconds": [round(s, 3) for s in seconds],
            "complete_conversion_median_seconds": round(statistics.median(seconds), 3),
            "ms_per_frame": round(statistics.median(seconds) / FRAMES * 1000, 3),
            "label_bytes": rounds[0][1],
            "added_pixels": rounds[0][2], "removed_pixels": rounds[0][3],
        }))
    print(json.dumps({"nearest_pair_alternatives": nearest_pair_alternatives()}))


if __name__ == "__main__":
    main()
