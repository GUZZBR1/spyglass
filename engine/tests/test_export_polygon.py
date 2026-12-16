"""YOLO-seg polygon conversion: seam merge, magnitude accounting, and
consistency between the serialised label, the sanitizer verdict and
the validator's cross-check of the conversion block.

Reference is the mask itself (model output), rasterised back from the
exact points the exporter serialises. The conversion is lossy by
construction; these tests pin how lossy, case by case, and that every
loss is on the record -- holes and sub-polygon fragments included.
"""

import json

import cv2
import numpy as np
import pytest
from PIL import Image

from spyglass_engine import export
from spyglass_engine.pipeline import annotate
from spyglass_engine.sanitize import Sanitizer
from spyglass_engine.validate import validate_dataset


def canvas(h=120, w=200):
    return np.zeros((h, w), np.uint8)


def rect(mask, y0, y1, x0, x1):
    mask[y0:y1, x0:x1] = 1
    return mask


def iou(mask, points):
    raster = np.zeros(mask.shape, np.uint8)
    if points:
        cv2.fillPoly(raster, [np.array(points, np.int32).reshape(-1, 1, 2)], 1)
    union = int((mask | raster).sum())
    return int((mask & raster).sum()) / union if union else 1.0


CASES = {}
CASES["simple"] = rect(canvas(), 20, 80, 30, 90)
_m = canvas(); rect(_m, 20, 70, 20, 60); CASES["two_equal_parts"] = rect(_m, 30, 80, 100, 140)
_m = canvas(); rect(_m, 10, 50, 10, 50); rect(_m, 60, 100, 80, 120)
CASES["three_parts"] = rect(_m, 20, 45, 150, 190)
_m = canvas(200, 400); rect(_m, 20, 70, 10, 60); CASES["far_parts"] = rect(_m, 120, 170, 340, 390)
_m = canvas(); rect(_m, 10, 110, 40, 160); _m[40:80, 80:120] = 0; CASES["hole_only"] = _m
_m = canvas(); rect(_m, 10, 110, 40, 160); _m[35:85, 75:125] = 0
CASES["hole_with_island"] = rect(_m, 55, 65, 95, 105)
_m = canvas(); rect(_m, 20, 80, 20, 80); CASES["small_fragment_3x3"] = rect(_m, 50, 53, 120, 123)
_m = canvas(); rect(_m, 20, 80, 20, 80); CASES["small_fragment_2x2"] = rect(_m, 50, 52, 120, 122)
_m = canvas(); rect(_m, 20, 80, 20, 80); _m[50, 120] = 1; CASES["single_pixel_fragment"] = _m
_m = canvas(); rect(_m, 20, 80, 20, 80); _m[50, 110:140] = 1; CASES["line_fragment"] = _m
_m = canvas()
for _i in range(80):
    _m[20 + _i // 2, 20 + _i] = 1
    _m[21 + _i // 2, 20 + _i] = 1
CASES["thin_diagonal"] = _m
_m = canvas(); rect(_m, 0, 60, 0, 70); CASES["touching_border"] = rect(_m, 60, 120, 130, 200)
_m = canvas()
_yy, _xx = np.mgrid[:120, :200]
_m[((_yy - 60) ** 2 + (_xx - 100) ** 2 < 45 ** 2)
   & ((_yy - 60) ** 2 + (_xx - 100) ** 2 > 25 ** 2)] = 1
CASES["donut"] = _m


@pytest.mark.parametrize("name", sorted(CASES))
def test_adversarial_cases(name):
    mask = CASES[name]
    points, conversion = export.polygon(mask)
    assert points is not None
    # Accounting must match an independent rasterisation of the points.
    raster = np.zeros(mask.shape, np.uint8)
    cv2.fillPoly(raster, [np.array(points, np.int32).reshape(-1, 1, 2)], 1)
    assert conversion["added_pixels"] == int((raster & ~mask).sum())
    assert conversion["removed_pixels"] == int((mask & ~raster).sum())
    assert conversion["lossy"] == bool(
        conversion["added_pixels"] or conversion["removed_pixels"]
        or conversion["unrepresentable_components"] or conversion["holes"])


def test_simple_and_thin_are_exact():
    for name in ("simple", "thin_diagonal"):
        points, conversion = export.polygon(CASES[name])
        assert iou(CASES[name], points) == 1.0
        assert conversion["parts"] == 1 and not conversion["merged"]
        assert not conversion["lossy"]


def test_disconnected_parts_are_joined_not_dropped():
    expected = {"two_equal_parts": (2, 0.99), "three_parts": (3, 0.98),
                "far_parts": (2, 0.94), "touching_border": (2, 0.99)}
    for name, (parts, floor) in expected.items():
        points, conversion = export.polygon(CASES[name])
        assert conversion["parts"] == parts and conversion["merged"]
        assert iou(CASES[name], points) >= floor
        assert conversion["removed_pixels"] == 0
        assert conversion["added_pixels"] > 0  # seam pixels, on the record
        assert conversion["lossy"]


def test_small_fragments_are_preserved_whatever_the_seam_cost():
    for name in ("small_fragment_3x3", "small_fragment_2x2"):
        points, conversion = export.polygon(CASES[name])
        assert conversion["parts"] == 2 and conversion["merged"]
        assert conversion["removed_pixels"] == 0
        # The seam costs more pixels than the fragment holds; the
        # fragment is preserved anyway and the cost is recorded.
        assert conversion["added_pixels"] > 9


def test_holes_are_filled_and_counted():
    points, conversion = export.polygon(CASES["hole_only"])
    assert conversion["holes"] == 1
    assert conversion["hole_pixels"] == 1600
    assert conversion["added_pixels"] == 1600
    assert conversion["lossy"]
    points, conversion = export.polygon(CASES["donut"])
    assert conversion["holes"] == 1 and conversion["hole_pixels"] > 0
    assert conversion["lossy"]


def test_hole_with_island_keeps_island_and_counts_hole():
    points, conversion = export.polygon(CASES["hole_with_island"])
    # The island inside the hole is covered by the filled outer
    # polygon; seam-joining it would punch its interior back out, so
    # it is not a segment. The hole fill around it is counted and
    # nothing is removed.
    assert conversion["parts"] == 1 and not conversion["merged"]
    assert conversion["holes"] == 1
    assert conversion["hole_pixels"] == 2400
    assert conversion["removed_pixels"] == 0


def test_unrepresentable_fragments_are_dropped_and_counted():
    points, conversion = export.polygon(CASES["single_pixel_fragment"])
    assert conversion["parts"] == 1
    assert conversion["unrepresentable_components"] == 1
    assert conversion["unrepresentable_pixels"] == 1
    assert conversion["removed_pixels"] == 1
    assert conversion["lossy"]
    points, conversion = export.polygon(CASES["line_fragment"])
    assert conversion["unrepresentable_components"] == 1
    assert conversion["unrepresentable_pixels"] == 30
    assert conversion["removed_pixels"] == 30


def test_no_representable_part_returns_none_with_accounting():
    mask = canvas()
    mask[10, 10] = 1
    points, conversion = export.polygon(mask)
    assert points is None
    assert conversion["unrepresentable_components"] == 1
    assert conversion["removed_pixels"] == 1
    assert conversion["lossy"]
    points, conversion = export.polygon(canvas())
    assert points is None and not conversion["lossy"]


def test_nearest_pair_matches_int64_brute_force():
    rng = np.random.default_rng(20261216)
    for limit in (640, 1920, 4096, 8192, 16384):
        for _ in range(60):
            accumulated = rng.integers(0, limit, (rng.integers(3, 400), 2))
            segment = rng.integers(0, limit, (rng.integers(3, 300), 2))
            i, j = export._nearest_pair(accumulated, segment)
            chosen = int(((accumulated[i] - segment[j]) ** 2).sum())
            optimal = int(((accumulated[:, None, :] - segment[None]) ** 2)
                          .sum(-1).min())
            assert chosen == optimal


def test_yolo_lines_block_aggregates_magnitude():
    detections = [
        {"class_id": 0, "score": 0.9, "box": [20, 20, 140, 80],
         "mask": CASES["two_equal_parts"]},
        {"class_id": 1, "score": 0.9, "box": [40, 10, 160, 110],
         "mask": CASES["hole_only"]},
        {"class_id": 0, "score": 0.9, "box": [20, 20, 80, 80],
         "mask": CASES["simple"]},
    ]
    lines, written, block = export.yolo_lines(detections, 200, 120, True)
    assert len(lines) == len(written) == 3
    assert block["lossless"] is False
    assert block["instances"] == 3 and block["skipped_instances"] == 0
    assert block["merged_instances"] == 1 and block["parts_joined"] == 1
    assert block["hole_instances"] == 1 and block["hole_pixels_filled"] == 1600
    assert block["lossy_instances"] == 2
    assert block["removed_pixels"] == 0 and block["added_pixels"] > 1600
    # Serialised points are exactly export.polygon's points, normalised.
    points, _ = export.polygon(CASES["two_equal_parts"])
    serialised = [float(v) for v in lines[0].split()[1:]]
    expected = [v / (200 if k % 2 == 0 else 120) for k, v in enumerate(points)]
    assert serialised == pytest.approx(expected, abs=1e-6)
    # Detection format: no polygon conversion, no block.
    lines, written, block = export.yolo_lines(detections, 200, 120, False)
    assert block is None and len(lines) == 3


def test_sanitizer_judges_the_serialised_polygon():
    mask = CASES["two_equal_parts"]
    detection = {"class_id": 0, "score": 0.9, "box": [20.0, 20.0, 140.0, 80.0],
                 "mask": mask}
    kept, dropped = Sanitizer(["obj"]).sanitize(
        [detection], "images/000000.jpg", 200, 120, "yolo-seg",
        polygon_fn=export.polygon)
    assert kept == [detection] and dropped == 0
    speck = canvas()
    speck[5, 5] = 1
    kept, dropped = Sanitizer(["obj"]).sanitize(
        [{"class_id": 0, "score": 0.9, "box": [5.0, 5.0, 6.0, 6.0],
          "mask": speck}],
        "images/000000.jpg", 200, 120, "yolo-seg", polygon_fn=export.polygon)
    assert kept == [] and dropped == 1


def _build_yolo_seg(tmp_path):
    folder = tmp_path / "in"
    folder.mkdir()
    Image.new("RGB", (200, 120), "white").save(folder / "a.png")

    def predict(image, concepts):
        return [{"class_id": 0, "score": 0.9, "box": [20.0, 20.0, 140.0, 80.0],
                 "mask": CASES["two_equal_parts"]}]

    out = tmp_path / "out"
    report = annotate([folder], ["obj"], out, predict, "yolo-seg")
    return out, report


def test_validator_crosses_conversion_block(tmp_path):
    out, report = _build_yolo_seg(tmp_path)
    manifest = json.loads((out / "manifest.json").read_text())
    assert report["polygon_conversion"] == manifest["polygon_conversion"]
    assert validate_dataset(out)["status"] == "passed"

    def tamper(path, mutate):
        data = json.loads(path.read_text())
        mutate(data)
        path.write_text(json.dumps(data))

    # Manifest/report divergence blocks.
    tamper(out / "manifest.json",
           lambda d: d["polygon_conversion"].update(added_pixels=0))
    assert validate_dataset(out)["status"] == "failed"
    tamper(out / "manifest.json",
           lambda d: d.update(polygon_conversion=report["polygon_conversion"]))
    assert validate_dataset(out)["status"] == "passed"
    # Claiming lossless blocks, in both files at once.
    for name in ("manifest.json", "report.json"):
        tamper(out / name,
               lambda d: d["polygon_conversion"].update(lossless=True))
    assert validate_dataset(out)["status"] == "failed"
    for name in ("manifest.json", "report.json"):
        tamper(out / name,
               lambda d: d["polygon_conversion"].update(lossless=False))
    # Instance count divergence blocks.
    for name in ("manifest.json", "report.json"):
        tamper(out / name,
               lambda d: d["polygon_conversion"].update(instances=99))
    assert validate_dataset(out)["status"] == "failed"


def test_merge_polygon_conversion_never_sums_schema_version():
    block = export.empty_polygon_conversion()
    frame = export.empty_polygon_conversion()
    frame.update(instances=2, added_pixels=10, removed_pixels=3)
    for _ in range(2000):
        export.merge_polygon_conversion(block, frame)
    assert block["schema_version"] == 1
    assert block["format"] == "yolo-seg" and block["lossless"] is False
    assert block["instances"] == 4000
    assert block["added_pixels"] == 20000 and block["removed_pixels"] == 6000


def test_validator_rejects_tampered_schema_version(tmp_path):
    out, report = _build_yolo_seg(tmp_path)
    assert report["polygon_conversion"]["schema_version"] == 1
    for name in ("manifest.json", "report.json"):
        path = out / name
        data = json.loads(path.read_text())
        data["polygon_conversion"]["schema_version"] = 2001
        path.write_text(json.dumps(data))
    result = validate_dataset(out)
    assert result["status"] == "failed"
    assert any(e["code"] == "unsupported_schema_version"
               for e in result["errors"])


def test_unrepresentable_masks_are_accounted_through_full_pipeline(tmp_path):
    # One image whose only mask is a single pixel, one whose only
    # mask is a 1px-wide line: the sanitizer drops both as
    # invalid_polygon before yolo_lines, and their magnitude must
    # still land in polygon_conversion, exactly once.
    folder = tmp_path / "in"
    folder.mkdir()
    Image.new("RGB", (200, 120), "white").save(folder / "a.png")
    Image.new("RGB", (200, 120), "white").save(folder / "b.png")
    pixel = canvas(); pixel[5, 5] = 1
    line = canvas(); line[10, 20:50] = 1
    masks = iter([pixel, line])

    def predict(image, concepts):
        mask = next(masks)
        ys, xs = np.nonzero(mask)
        return [{"class_id": 0, "score": 0.9,
                 "box": [float(xs.min()), float(ys.min()),
                         float(xs.max() + 1), float(ys.max() + 1)],
                 "mask": mask}]

    out = tmp_path / "out"
    report = annotate([folder], ["obj"], out, predict, "yolo-seg")
    manifest = json.loads((out / "manifest.json").read_text())
    block = report["polygon_conversion"]
    assert block == manifest["polygon_conversion"]
    assert block["schema_version"] == 1
    assert block["instances"] == 0
    assert block["skipped_instances"] == 2
    assert block["unrepresentable_components"] == 2
    assert block["unrepresentable_pixels"] == 31
    assert block["removed_pixels"] == 31
    assert block["added_pixels"] == 0
    assert block["lossy_instances"] == 2
    assert report["sanitization"]["dropped_by_reason"] == {"invalid_polygon": 2}
    assert len(report["images_emptied_by_sanitization"]) == 2
    assert validate_dataset(out)["status"] == "passed"
    warnings = [w["code"] for w in report["validation"]["warnings"]]
    assert "zero_objects_after_sanitization" in warnings
    assert "zero_objects" not in warnings


def test_nearest_pair_adversarial_float32_counterexample():
    # Review counterexample: (10000, 0) and (10000, 1) against (0, 0)
    # have squared distances 100000000 and 100000001, which float32
    # rounds to the same 10000.0 -- a float32 matcher may pick the
    # worse pair. Sized to force the large-input path.
    accumulated = np.zeros((5000, 2), np.int64)
    segment = np.vstack([[[10000, 1], [10000, 0]],
                         np.tile([20000, 20000], (4000, 1))]).astype(np.int64)
    i, j = export._nearest_pair(accumulated, segment)
    assert int(((accumulated[i] - segment[j]) ** 2).sum()) == 100_000_000
    assert tuple(segment[j]) == (10000, 0)


def test_nearest_pair_large_coordinates_large_inputs():
    rng = np.random.default_rng(20261217)
    for _ in range(40):
        accumulated = rng.integers(0, 16384, (rng.integers(200, 900), 2))
        segment = rng.integers(0, 16384, (rng.integers(200, 700), 2))
        i, j = export._nearest_pair(accumulated, segment)
        chosen = int(((accumulated[i] - segment[j]) ** 2).sum())
        optimal = int(((accumulated[:, None, :] - segment[None]) ** 2)
                      .sum(-1).min())
        assert chosen == optimal
