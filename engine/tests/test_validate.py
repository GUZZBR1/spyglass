"""Structural self-validation: corrupt deliveries must block, legitimate
negatives must never block. Datasets are built through the real pipeline
with a fake predictor, then corrupted on disk — the validator reads files,
so the corruption has to be in the files."""

import json

import numpy as np
import pytest
from PIL import Image

from spyglass_engine.pipeline import annotate
from spyglass_engine.validate import DatasetValidationError, validate_dataset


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


def test_pipeline_blocks_degenerate_box_before_delivery(images, tmp_path):
    # The clamp in the YOLO exporter cannot save a zero-width box; the
    # validator must stop the job instead of delivering it.
    degenerate = lambda image, concepts: [_detection(box=(20.0, 10.0, 20.0, 30.0))]  # noqa: E731
    with pytest.raises(DatasetValidationError):
        annotate([images], ["hand"], tmp_path / "out", degenerate, "yolo")
    on_disk = json.loads((tmp_path / "out" / "report.json").read_text())
    assert on_disk["validation"]["status"] == "failed"
    assert "degenerate_box" in codes(on_disk["validation"])


def test_pipeline_blocks_out_of_range_class_id(images, tmp_path):
    bad = lambda image, concepts: [_detection(class_id=5)]  # noqa: E731
    with pytest.raises(DatasetValidationError):
        annotate([images], ["hand"], tmp_path / "out", bad, "coco")
    on_disk = json.loads((tmp_path / "out" / "report.json").read_text())
    assert "invalid_class_id" in codes(on_disk["validation"])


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
