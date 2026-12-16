"""Structural self-validation: corrupt deliveries must block, legitimate
negatives must never block. Datasets are built through the real pipeline
with a fake predictor, then corrupted on disk — the validator reads files,
so the corruption has to be in the files."""

import json

import numpy as np
import pytest
from PIL import Image

from spyglass_engine.pipeline import annotate
from spyglass_engine.validate import validate_dataset


def _detection(class_id=0, box=(20.0, 10.0, 60.0, 30.0)):
    mask = np.zeros((80, 100), bool)
    mask[10:30, 20:60] = True
    return {"class_id": class_id, "score": 0.9, "box": list(box), "mask": mask}


@pytest.fixture
def images(tmp_path):
    folder = tmp_path / "in"
    folder.mkdir()
    for name in ("a.png", "b.png"):
        Image.new("RGB", (100, 80), "white").save(folder / name)
    return folder


def build(images, tmp_path, fmt="coco", predict=None, concepts=("hand", "screwdriver")):
    out = tmp_path / f"out-{fmt}"
    report = annotate([images], list(concepts), out,
                      predict or (lambda image, concepts: [_detection()]), fmt)
    return out, report


def codes(validation):
    return {error["code"] for error in validation["errors"]}


def rewrite(path, mutate):
    data = json.loads(path.read_text())
    mutate(data)
    path.write_text(json.dumps(data))


@pytest.mark.parametrize("fmt", ["coco", "yolo", "yolo-seg"])
def test_valid_dataset_passes_and_report_carries_the_block(images, tmp_path, fmt):
    out, report = build(images, tmp_path, fmt)
    validation = report["validation"]
    assert validation["schema_version"] == 1
    assert validation["status"] == "passed"
    assert validation["structural_integrity"] is True
    assert validation["errors"] == []
    assert validation["semantic_quality"] == "not_validated"
    assert validation["evaluation_ready"] is False  # unsplit state, from split
    assert validation["duration_seconds"] >= 0
    # The block on disk is the block returned, and re-validating the
    # delivered files (validation block included) still passes.
    on_disk = json.loads((out / "report.json").read_text())
    assert on_disk["validation"] == validation
    assert validate_dataset(out)["status"] == "passed"


def test_duplicate_coco_image_id_blocks(images, tmp_path):
    out, _ = build(images, tmp_path)
    rewrite(out / "annotations.json", lambda d: d["images"][1].update(id=d["images"][0]["id"]))
    validation = validate_dataset(out)
    assert validation["status"] == "failed"
    assert "duplicate_image_id" in codes(validation)


def test_duplicate_coco_category_id_blocks(images, tmp_path):
    out, _ = build(images, tmp_path)
    rewrite(out / "annotations.json", lambda d: d["categories"][1].update(id=d["categories"][0]["id"]))
    assert "duplicate_category_id" in codes(validate_dataset(out))


def test_missing_referenced_image_blocks(images, tmp_path):
    out, _ = build(images, tmp_path)
    (out / "images" / "000000.jpg").unlink()
    assert "missing_image" in codes(validate_dataset(out))


def test_invalid_category_reference_blocks(images, tmp_path):
    out, _ = build(images, tmp_path)
    rewrite(out / "annotations.json", lambda d: d["annotations"][0].update(category_id=99))
    assert "invalid_category_ref" in codes(validate_dataset(out))


def test_degenerate_coco_box_blocks(images, tmp_path):
    out, _ = build(images, tmp_path)
    rewrite(out / "annotations.json",
            lambda d: d["annotations"][0].update(bbox=[20.0, 10.0, 0.0, 20.0]))
    assert "degenerate_box" in codes(validate_dataset(out))


def test_non_finite_coordinate_blocks(images, tmp_path):
    out, _ = build(images, tmp_path)
    path = out / "annotations.json"
    data = json.loads(path.read_text())
    data["annotations"][0]["bbox"][0] = float("nan")
    path.write_text(json.dumps(data))  # writes the NaN token, as a corrupt export would
    assert "invalid_box" in codes(validate_dataset(out))


def test_corrupt_rle_blocks(images, tmp_path):
    out, _ = build(images, tmp_path)
    # Truncated counts: runs no longer sum to the pixel count.
    rewrite(out / "annotations.json",
            lambda d: d["annotations"][0]["segmentation"].update(
                counts=d["annotations"][0]["segmentation"]["counts"][:-2]))
    assert "invalid_rle" in codes(validate_dataset(out))


def test_rle_area_mismatch_blocks(images, tmp_path):
    out, _ = build(images, tmp_path)
    rewrite(out / "annotations.json", lambda d: d["annotations"][0].update(area=1))
    assert "area_mismatch" in codes(validate_dataset(out))


def test_missing_yolo_label_blocks(images, tmp_path):
    out, _ = build(images, tmp_path, "yolo")
    (out / "labels" / "000001.txt").unlink()
    assert "missing_label" in codes(validate_dataset(out))


def test_yolo_class_out_of_range_blocks(images, tmp_path):
    out, _ = build(images, tmp_path, "yolo")
    label = out / "labels" / "000000.txt"
    label.write_text("7 " + label.read_text().split(" ", 1)[1])
    assert "invalid_class_id" in codes(validate_dataset(out))


def test_yolo_coordinate_out_of_range_and_degenerate_block(images, tmp_path):
    out, _ = build(images, tmp_path, "yolo")
    (out / "labels" / "000000.txt").write_text("0 1.5 0.5 0.4 0.25\n")
    assert "coordinate_out_of_range" in codes(validate_dataset(out))
    (out / "labels" / "000000.txt").write_text("0 0.5 0.5 0.0 0.25\n")
    assert "degenerate_box" in codes(validate_dataset(out))
    (out / "labels" / "000000.txt").write_text("0 nan 0.5 0.4 0.25\n")
    assert "invalid_coordinate" in codes(validate_dataset(out))


def test_invalid_yolo_seg_polygon_blocks(images, tmp_path):
    out, _ = build(images, tmp_path, "yolo-seg")
    (out / "labels" / "000000.txt").write_text("0 0.2 0.2 0.6 0.2\n")  # two points
    assert "invalid_polygon" in codes(validate_dataset(out))
    (out / "labels" / "000000.txt").write_text("0 0.2 0.2 0.6 0.2 0.9 0.2\n")  # collinear, zero area
    assert "invalid_polygon" in codes(validate_dataset(out))


def test_manifest_report_count_divergence_blocks(images, tmp_path):
    out, _ = build(images, tmp_path)
    rewrite(out / "report.json", lambda d: d.update(objects=d["objects"] + 1))
    assert "report_mismatch" in codes(validate_dataset(out))


def test_annotation_count_divergence_blocks(images, tmp_path):
    out, _ = build(images, tmp_path)
    rewrite(out / "annotations.json", lambda d: d["annotations"].pop())
    assert "count_mismatch" in codes(validate_dataset(out))


def test_zero_detections_dataset_is_legitimate(images, tmp_path):
    out, report = build(images, tmp_path, predict=lambda image, concepts: [])
    assert report["validation"]["status"] == "passed"
    assert report["objects"] == 0
    warning_codes = {w["code"] for w in report["validation"]["warnings"]}
    assert "zero_objects" in warning_codes


def test_negative_images_and_rare_class_are_legitimate(images, tmp_path):
    calls = {"n": 0}

    def predict(image, concepts):
        calls["n"] += 1
        # First image: one rare-class object. Second: negative.
        return [_detection(class_id=1)] if calls["n"] == 1 else []

    out, report = build(images, tmp_path, predict=predict)
    assert report["validation"]["status"] == "passed"
    assert report["images_without_detections"] == ["images/000001.jpg"]
    assert report["objects_per_class"] == {"hand": 0, "screwdriver": 1}


def test_class_imbalance_warns_but_never_blocks(tmp_path):
    folder = tmp_path / "in"
    folder.mkdir()
    Image.new("RGB", (100, 80), "white").save(folder / "a.png")
    many = [_detection(0) for _ in range(20)] + [_detection(1)]
    out, report = build(folder, tmp_path, predict=lambda image, concepts: many)
    assert report["validation"]["status"] == "passed"
    assert "class_imbalance" in {w["code"] for w in report["validation"]["warnings"]}


def test_pipeline_drops_degenerate_box_and_records_it(images, tmp_path):
    # One invalid annotation must not sink the job: it is dropped before
    # export, recorded with reason/class/image, and the image it emptied
    # is flagged potentially incomplete instead of a trusted negative.
    degenerate = lambda image, concepts: [_detection(box=(20.0, 10.0, 20.0, 30.0))]  # noqa: E731
    report = annotate([images], ["hand"], tmp_path / "out", degenerate, "yolo")
    assert report["validation"]["status"] == "passed"
    assert report["objects"] == 0
    sanitization = report["sanitization"]
    assert sanitization["dropped_total"] == 2
    assert sanitization["dropped_by_reason"] == {"degenerate_box": 2}
    assert sanitization["dropped_by_class"] == {"hand": 2}
    assert sanitization["drops"][0]["image"] == "images/000000.jpg"
    assert report["images_emptied_by_sanitization"] == [
        "images/000000.jpg", "images/000001.jpg"]
    warning_codes = {w["code"] for w in report["validation"]["warnings"]}
    assert "zero_objects_after_sanitization" in warning_codes
    assert "zero_objects" not in warning_codes
    manifest = json.loads((tmp_path / "out" / "manifest.json").read_text())
    assert all(e["potentially_incomplete"] for e in manifest["images"])
    assert manifest["sanitization"] == sanitization


def test_pipeline_drops_out_of_range_class_id(images, tmp_path):
    bad = lambda image, concepts: [_detection(class_id=5), _detection()]  # noqa: E731
    report = annotate([images], ["hand"], tmp_path / "out", bad, "coco")
    assert report["validation"]["status"] == "passed"
    assert report["objects"] == 2  # the valid detection on each image survives
    assert report["sanitization"]["dropped_by_reason"] == {"invalid_class_id": 2}
    assert report["sanitization"]["drops"][0]["class"] is None
    assert report["images_emptied_by_sanitization"] == []


def test_all_detections_invalid_is_not_a_trusted_negative(images, tmp_path):
    empty_mask = np.zeros((80, 100), bool)
    predict = lambda image, concepts: [  # noqa: E731
        {**_detection(), "mask": empty_mask},
        {**_detection(), "score": 1.7},
        {**_detection(), "score": float("nan")},
    ]
    report = annotate([images], ["hand"], tmp_path / "out", predict, "coco")
    assert report["objects"] == 0
    assert report["sanitization"]["dropped_by_reason"] == {
        "empty_mask": 2, "invalid_score": 4}
    assert len(report["images_emptied_by_sanitization"]) == 2
    warning_codes = {w["code"] for w in report["validation"]["warnings"]}
    assert "zero_objects_after_sanitization" in warning_codes
    assert "potentially_incomplete_images" in warning_codes
    assert any("potentially incomplete" in line for line in report["limitations"])


def test_genuine_negative_is_not_flagged_incomplete(images, tmp_path):
    report = annotate([images], ["hand"], tmp_path / "out",
                      lambda image, concepts: [], "coco")
    assert report["sanitization"]["dropped_total"] == 0
    assert report["images_emptied_by_sanitization"] == []
    warning_codes = {w["code"] for w in report["validation"]["warnings"]}
    assert "zero_objects" in warning_codes
    assert "potentially_incomplete_images" not in warning_codes


def test_sanitization_consistency_across_export_manifest_report_preview(images, tmp_path):
    calls = {"n": 0}

    def predict(image, concepts):
        calls["n"] += 1
        if calls["n"] == 1:
            return [_detection(), _detection(box=(0.0, 0.0, 0.0, 5.0))]
        return [_detection(box=(0.0, 0.0, 0.0, 5.0))]

    out = tmp_path / "out"
    report = annotate([images], ["hand"], out, predict, "yolo-seg")
    assert report["objects"] == 1
    assert report["images_without_detections"] == ["images/000001.jpg"]
    assert report["images_emptied_by_sanitization"] == ["images/000001.jpg"]
    manifest = json.loads((out / "manifest.json").read_text())
    assert [len(e["objects"]) for e in manifest["images"]] == [1, 0]
    assert manifest["images"][1]["potentially_incomplete"] is True
    assert (out / "labels" / "000001.txt").read_text() == ""
    assert len((out / "labels" / "000000.txt").read_text().splitlines()) == 1
    assert report["preview"] == "preview.jpg" and (out / "preview.jpg").exists()
    assert validate_dataset(out)["status"] == "passed"


def test_empty_mask_and_invalid_score_block_in_written_artifact(images, tmp_path):
    # Sanitization drops these before export; if they reach the written
    # artifact anyway (regression), the strict validator still blocks.
    out, _ = build(images, tmp_path)
    rewrite(out / "annotations.json", lambda d: d["annotations"][0].update(score=2.0))
    assert "invalid_score" in codes(validate_dataset(out))


def test_duplicate_annotation_id_blocks(images, tmp_path):
    out, _ = build(images, tmp_path)
    rewrite(out / "annotations.json",
            lambda d: d["annotations"][1].update(id=d["annotations"][0]["id"]))
    assert "duplicate_annotation_id" in codes(validate_dataset(out))


def test_dimension_mismatch_blocks(images, tmp_path):
    out, _ = build(images, tmp_path)
    rewrite(out / "annotations.json", lambda d: d["images"][0].update(width=999))
    assert "dimension_mismatch" in codes(validate_dataset(out))


def test_data_yaml_class_mismatch_blocks(images, tmp_path):
    out, _ = build(images, tmp_path, "yolo")
    text = (out / "data.yaml").read_text().replace('"hand"', '"glove"')
    (out / "data.yaml").write_text(text)
    assert "class_mismatch" in codes(validate_dataset(out))


def test_unlisted_image_and_label_block(images, tmp_path):
    out, _ = build(images, tmp_path, "yolo")
    Image.new("RGB", (100, 80), "black").save(out / "images" / "999999.jpg")
    (out / "labels" / "999999.txt").write_text("")
    found = codes(validate_dataset(out))
    assert "unlisted_image" in found and "unlisted_label" in found


def test_unexpected_root_file_blocks(images, tmp_path):
    out, _ = build(images, tmp_path)
    (out / "stray.txt").write_text("x")
    assert "unexpected_file" in codes(validate_dataset(out))


def test_preview_path_escape_blocks(images, tmp_path):
    out, _ = build(images, tmp_path)
    rewrite(out / "report.json", lambda d: d.update(preview="../outside.jpg"))
    assert "unsafe_path" in codes(validate_dataset(out))


def test_issue_caps_include_truncation_notes(images, tmp_path):
    out, _ = build(images, tmp_path, "yolo")
    label = out / "labels" / "000000.txt"
    label.write_text("9 0.5 0.5 0.1 0.1\n" * 150)
    validation = validate_dataset(out)
    assert len(validation["errors"]) <= 100
    assert validation["errors"][-1]["code"] == "errors_truncated"


def test_rle_run_decoding_matches_pycocotools():
    from pycocotools import mask as coco_mask

    from spyglass_engine.validate import _rle_runs

    rng = np.random.default_rng(7)
    for shape in [(80, 100), (37, 53), (1, 10), (10, 1)]:
        for density in (0.0, 0.05, 0.5, 1.0):
            mask = (rng.random(shape) < density).astype(np.uint8)
            encoded = coco_mask.encode(np.asfortranarray(mask))
            runs = _rle_runs(encoded["counts"].decode("ascii"))
            assert sum(runs) == shape[0] * shape[1]
            assert sum(runs[1::2]) == int(mask.sum())


def test_partially_emptied_image_is_potentially_incomplete(images, tmp_path):
    # 10 detected, 3 dropped: survivors remain, but the image may be
    # missing annotations and must say so — without becoming a negative.
    def predict(image, concepts):
        return [_detection() for _ in range(7)] + \
            [_detection(box=(20.0, 10.0, 20.0, 30.0)) for _ in range(3)]

    out = tmp_path / "out"
    report = annotate([images], ["hand"], out, predict, "coco")
    assert report["validation"]["status"] == "passed"
    assert report["objects"] == 14
    assert report["images_without_detections"] == []
    assert report["images_potentially_incomplete"] == [
        "images/000000.jpg", "images/000001.jpg"]
    assert report["images_emptied_by_sanitization"] == []
    manifest = json.loads((out / "manifest.json").read_text())
    for entry in manifest["images"]:
        assert entry["potentially_incomplete"] is True
        assert entry["dropped_detections"] == 3
        assert len(entry["objects"]) == 7
    assert "potentially_incomplete_images" in \
        {w["code"] for w in report["validation"]["warnings"]}
    assert any("potentially incomplete" in line for line in report["limitations"])
    assert validate_dataset(out)["status"] == "passed"


def test_no_drops_no_incomplete_flag(images, tmp_path):
    out, report = build(images, tmp_path)
    assert report["images_potentially_incomplete"] == []
    manifest = json.loads((out / "manifest.json").read_text())
    assert all("potentially_incomplete" not in e for e in manifest["images"])
    assert all("dropped_detections" not in e for e in manifest["images"])


def test_yolo_seg_polygon_verdict_matches_exporter_on_adversarial_masks(images, tmp_path):
    # The sanitizer must judge the exact polygon the exporter writes,
    # from the full mask. A box-crop shortcut diverges on these shapes:
    # valid fragment outside the box with an invalid interior, valid
    # interior with fragments outside, mask touching the box border,
    # box smaller than the mask.
    def mask_with(*rects):
        mask = np.zeros((80, 100), bool)
        for y0, y1, x0, x1 in rects:
            mask[y0:y1, x0:x1] = True
        return mask

    cases = [
        # single pixel inside the box, big valid blob outside: exporter
        # writes the blob polygon, so the detection survives.
        (mask_with((15, 16, 25, 26), (50, 70, 60, 90)), True),
        # valid interior, zero-area line fragment outside: survives.
        (mask_with((15, 25, 25, 35), (60, 61, 0, 100)), True),
        # fragmented: largest contour outside the box, smaller inside.
        (mask_with((15, 20, 25, 30), (50, 75, 55, 95)), True),
        # mask exactly filling the box, touching every border.
        (mask_with((10, 30, 20, 60)), True),
        # box smaller than the mask, mask valid everywhere.
        (mask_with((5, 40, 10, 70)), True),
        # only a single pixel anywhere: no valid polygon, dropped.
        (mask_with((15, 16, 25, 26)), False),
        # only a zero-area line: dropped.
        (mask_with((15, 16, 20, 60)), False),
    ]
    for index, (mask, survives) in enumerate(cases):
        detection = {**_detection(box=(20.0, 10.0, 60.0, 30.0)), "mask": mask}
        out = tmp_path / f"out-{index}"
        report = annotate([images], ["hand"], out,
                          lambda image, concepts, d=detection: [d], "yolo-seg")
        assert report["validation"]["status"] == "passed", index
        assert (report["objects"] == 2) is survives, index
        label = (out / "labels" / "000000.txt").read_text()
        assert bool(label.strip()) is survives, index
