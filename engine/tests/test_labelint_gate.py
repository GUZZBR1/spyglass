"""labelint as an independent external validator (CI only, pinned).

The engine CI job does not install labelint, so these tests skip there; the
dedicated labelint workflow installs the pinned version and sets
SPYGLASS_REQUIRE_LABELINT=1, which turns a missing binary into a failure
instead of a skip. Policy and exception rules are documented in
labelint_gate.py.
"""

import json
import os
import shutil

import pytest

import labelint_gate as gate


@pytest.fixture(scope="module")
def labelint():
    binary = gate.labelint_binary()
    if not binary:
        if os.environ.get("SPYGLASS_REQUIRE_LABELINT"):
            pytest.fail(f"labelint required but not found; "
                        f"pip install labelint=={gate.PINNED_LABELINT}")
        pytest.skip("labelint not installed (external CI validator only)")
    return binary


def issue(rule, severity="warning", message="planted"):
    return {"rule": rule, "severity": severity, "message": message}


def report(*issues, images=3):
    return {"summary": {"images": images}, "issues": list(issues)}


# --- severity policy (pure, no binary needed) -------------------------------

def test_errors_block_and_quality_warnings_do_not():
    blocking, excused, quality = gate.evaluate(report(
        issue("not-normalized", "error"),
        issue("duplicate-box"),
        issue("conflicting-labels"),  # city bus / bus: deliberate, see gate docs
        issue("tiny-box"),
        issue("unused-class"),
        issue("empty-label", "note"),
    ))
    assert [i["rule"] for i in blocking] == ["not-normalized"]
    assert excused == []
    assert len(quality) == 5


def test_missing_label_blocks_even_though_labelint_warns():
    # The exporter writes a label file for every image; a missing one is a
    # lost file, not a quality issue.
    blocking, _, _ = gate.evaluate(report(issue("missing-label")))
    assert [i["rule"] for i in blocking] == ["missing-label"]


def test_unknown_warning_blocks_until_a_human_classifies_it():
    blocking, _, _ = gate.evaluate(report(issue("some-future-rule")))
    assert [i["rule"] for i in blocking] == ["some-future-rule"]


def test_split_leakage_excused_only_for_the_exact_unsplit_shape(tmp_path):
    images = tmp_path / "images"
    images.mkdir()
    message = (f"split `val` is the same as split `train` (`{images}`): "
               "all 3 of its images are in both splits")
    leak = issue("split-leakage", "error", message)
    _, excused, _ = gate.evaluate(report(leak), unsplit_dir=images)
    assert excused == [leak]
    # No verified unsplit shape: blocks.
    blocking, _, _ = gate.evaluate(report(leak))
    assert blocking == [leak]
    # A copy leaking between distinct splits is a different message: blocks
    # even when an unsplit directory was verified for another dataset.
    real = issue("split-leakage", "error",
                 "image in split `val` is a copy of `images/000000.jpg` in split `train`")
    blocking, _, _ = gate.evaluate(report(real), unsplit_dir=images)
    assert blocking == [real]
    # Same-directory message but only some images shared: not our shape.
    partial = issue("split-leakage", "error", message.replace("all 3", "all 1"))
    blocking, _, _ = gate.evaluate(report(partial), unsplit_dir=images)
    assert blocking == [partial]


def test_area_mismatch_excused_only_after_our_own_rle_check():
    mismatch = issue("area-mismatch")
    _, excused, _ = gate.evaluate(report(mismatch), coco_area_verified=True)
    assert excused == [mismatch]
    blocking, _, _ = gate.evaluate(report(mismatch))
    assert blocking == [mismatch]


def test_unsplit_shape_detection(tmp_path):
    (tmp_path / "images").mkdir()
    (tmp_path / "data.yaml").write_text(
        'train: images\nval: images\nnames:\n  0: "hand"\n')
    assert gate.unsplit_images_dir(tmp_path) == (tmp_path / "images").resolve()
    (tmp_path / "data.yaml").write_text(
        'train: images\nval: val/images\nnames:\n  0: "hand"\n')
    assert gate.unsplit_images_dir(tmp_path) is None


# --- real exports through the real pipeline ---------------------------------

@pytest.mark.parametrize("fmt", ["coco", "yolo", "yolo-seg"])
def test_valid_export_passes_the_gate(labelint, tmp_path, fmt):
    dataset = gate.make_fixture(tmp_path, fmt)
    result = gate.gate_dataset(dataset, fmt)
    gate.verify_fixture(dataset, fmt, result)
    print("\n".join(gate.describe(result)))
    assert result["blocking"] == []
    if fmt == "coco":
        # The L-shaped mask makes area != bbox area on every image, so the
        # documented exception must be what excused these.
        assert {i["rule"] for i in result["excused"]} == {"area-mismatch"}
        assert len(result["excused"]) == 3
    else:
        assert [i["rule"] for i in result["excused"]] == ["split-leakage"]


def test_coco_area_check_has_teeth(labelint, tmp_path):
    dataset = gate.make_fixture(tmp_path, "coco")
    assert gate.verify_coco_area(dataset / "annotations.json") == 6
    data = json.loads((dataset / "annotations.json").read_text())
    data["annotations"][0]["area"] += 1  # no longer the RLE mask area
    (dataset / "annotations.json").write_text(json.dumps(data))
    with pytest.raises(AssertionError, match="RLE mask area"):
        gate.verify_coco_area(dataset / "annotations.json")
    with pytest.raises(AssertionError, match="RLE mask area"):
        gate.gate_dataset(dataset, "coco")


# --- planted defects: labelint must catch what it is there for --------------
# The exporter clamps coordinates and only writes defined class ids, so
# these defects are planted post-export, in a copy of a valid fixture --
# they simulate a future exporter regression or a corrupted delivery, which
# is exactly what an independent validator exists to catch.

def planted(tmp_path, fmt="yolo"):
    source = gate.make_fixture(tmp_path / "valid", fmt)
    dataset = tmp_path / "planted"
    shutil.copytree(source, dataset)
    return dataset


def rules(issues):
    return [i["rule"] for i in issues]


def test_planted_not_normalized_coordinate_blocks(labelint, tmp_path):
    dataset = planted(tmp_path)
    with open(dataset / "labels" / "000000.txt", "a") as labels:
        labels.write("0 1.500000 0.500000 0.200000 0.200000\n")
    result = gate.gate_dataset(dataset, "yolo")
    assert "not-normalized" in rules(result["blocking"])


def test_planted_class_id_out_of_range_blocks(labelint, tmp_path):
    dataset = planted(tmp_path)
    with open(dataset / "labels" / "000000.txt", "a") as labels:
        labels.write("9 0.500000 0.500000 0.200000 0.200000\n")
    result = gate.gate_dataset(dataset, "yolo")
    assert "class-out-of-range" in rules(result["blocking"])


def test_planted_missing_image_blocks(labelint, tmp_path):
    dataset = planted(tmp_path)
    (dataset / "images" / "000001.jpg").unlink()
    result = gate.gate_dataset(dataset, "yolo")
    assert "missing-image" in rules(result["blocking"])


def test_planted_missing_label_blocks(labelint, tmp_path):
    dataset = planted(tmp_path)
    (dataset / "labels" / "000001.txt").unlink()
    result = gate.gate_dataset(dataset, "yolo")
    assert "missing-label" in rules(result["blocking"])


def test_planted_duplicate_and_conflicting_boxes_warn_without_blocking(labelint, tmp_path):
    dataset = planted(tmp_path)
    label_file = dataset / "labels" / "000000.txt"
    first = label_file.read_text().splitlines()[0]
    with open(label_file, "a") as labels:
        labels.write(first + "\n")                 # duplicate-box, same class
        labels.write("1" + first[1:] + "\n")       # conflicting-labels, other class
    result = gate.gate_dataset(dataset, "yolo")
    print("\n".join(gate.describe(result)))
    assert result["blocking"] == []
    assert {"duplicate-box", "conflicting-labels"} <= set(rules(result["quality"]))


def test_real_leakage_between_distinct_splits_blocks(labelint, tmp_path):
    # The split-leakage exception covers only train == val == same directory.
    # A copy of a train image in a separate val split must still block.
    dataset = planted(tmp_path)
    (dataset / "val" / "images").mkdir(parents=True)
    (dataset / "val" / "labels").mkdir(parents=True)
    shutil.copy(dataset / "images" / "000000.jpg", dataset / "val" / "images" / "copy.jpg")
    shutil.copy(dataset / "labels" / "000000.txt", dataset / "val" / "labels" / "copy.txt")
    yaml = (dataset / "data.yaml").read_text().replace("val: images", "val: val/images")
    (dataset / "data.yaml").write_text(yaml)
    result = gate.gate_dataset(dataset, "yolo")
    assert "split-leakage" in rules(result["blocking"])
    assert result["excused"] == []


def test_planted_coco_dangling_reference_blocks(labelint, tmp_path):
    dataset = planted(tmp_path, "coco")
    data = json.loads((dataset / "annotations.json").read_text())
    data["annotations"][0]["category_id"] = 99
    (dataset / "annotations.json").write_text(json.dumps(data))
    result = gate.gate_dataset(dataset, "coco")
    assert result["blocking"], "dangling COCO category must block"
    assert set(rules(result["blocking"])) & {"invalid-reference", "class-out-of-range"}


def test_unexpected_labelint_exit_fails_even_with_json(monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setattr(gate, "labelint_binary", lambda: "labelint")
    monkeypatch.setattr(gate.subprocess, "run", lambda *args, **kwargs: SimpleNamespace(
        returncode=3, stdout='{"issues": [], "summary": {}}', stderr="crashed"))
    with pytest.raises(RuntimeError, match="exit 3"):
        gate.run_labelint("data.yaml")


@pytest.mark.parametrize("fmt", ["yolo", "yolo-seg"])
def test_fixture_rejects_lost_annotations(labelint, tmp_path, fmt):
    dataset = gate.make_fixture(tmp_path, fmt)
    for path in (dataset / "labels").glob("*.txt"):
        path.write_text("")
    result = gate.gate_dataset(dataset, fmt)
    assert result["blocking"] == []  # Empty labels remain valid for real datasets.
    with pytest.raises(ValueError, match="expected 3 images and 6 annotations"):
        gate.verify_fixture(dataset, fmt, result)


def test_segmentation_fixture_rejects_detection_boxes(labelint, tmp_path):
    dataset = gate.make_fixture(tmp_path, "yolo-seg")
    for path in (dataset / "labels").glob("*.txt"):
        path.write_text("0 0.42 0.375 0.44 0.5\n1 0.725 0.78125 0.25 0.1875\n")
    result = gate.gate_dataset(dataset, "yolo-seg")
    assert result["blocking"] == []
    with pytest.raises(ValueError, match="expected polygon coordinates"):
        gate.verify_fixture(dataset, "yolo-seg", result)


def test_fixture_rejects_coco_bbox_regression(labelint, tmp_path):
    dataset = gate.make_fixture(tmp_path, "coco")
    path = dataset / "annotations.json"
    data = json.loads(path.read_text())
    box = data["annotations"][0]["bbox"]
    box[2], box[3] = box[3], box[2]
    path.write_text(json.dumps(data))
    result = gate.gate_dataset(dataset, "coco")
    assert result["blocking"] == []
    with pytest.raises(ValueError, match="unexpected fixture bbox"):
        gate.verify_fixture(dataset, "coco", result)


def test_fixture_rejects_duplicate_image(labelint, tmp_path):
    dataset = gate.make_fixture(tmp_path, "yolo")
    shutil.copyfile(dataset / "images/000000.jpg", dataset / "images/000001.jpg")
    result = gate.gate_dataset(dataset, "yolo")
    assert "duplicate-image" in rules(result["quality"])
    with pytest.raises(ValueError, match="unexpected quality findings"):
        gate.verify_fixture(dataset, "yolo", result)


def test_fixture_rejects_lost_coco_class(labelint, tmp_path):
    dataset = gate.make_fixture(tmp_path, "coco")
    path = dataset / "annotations.json"
    data = json.loads(path.read_text())
    for ann in data["annotations"]:
        ann["category_id"] = 1
    path.write_text(json.dumps(data))
    result = gate.gate_dataset(dataset, "coco")
    assert "unused-class" in rules(result["quality"])
    with pytest.raises(ValueError, match="unexpected quality findings|one annotation per fixture class"):
        gate.verify_fixture(dataset, "coco", result)


def test_fixture_rejects_rectangular_segmentation(labelint, tmp_path):
    dataset = gate.make_fixture(tmp_path, "yolo-seg")
    path = dataset / "labels/000000.txt"
    rows = path.read_text().splitlines()
    rows[0] = "0 0.20 0.125 0.63 0.125 0.63 0.6125 0.20 0.6125"
    path.write_text("\n".join(rows) + "\n")
    result = gate.gate_dataset(dataset, "yolo-seg")
    assert result["blocking"] == []
    with pytest.raises(ValueError, match="expected L-shaped fixture polygon"):
        gate.verify_fixture(dataset, "yolo-seg", result)


def test_seam_joined_polygon_passes_the_gate(labelint, tmp_path):
    """A disconnected instance exported as one seam-joined polygon is
    not flagged by the external validator (pinned version only; this
    proves compatibility with labelint 0.15.0, not with every tool)."""
    import numpy as np
    from PIL import Image

    from spyglass_engine.pipeline import annotate

    folder = tmp_path / "in"
    folder.mkdir()
    for index, base in enumerate([(200, 30, 30), (30, 200, 30)]):
        Image.new("RGB", (200, 120), base).save(folder / f"{index}.png")

    def predict(image, concepts):
        mask = np.zeros((120, 200), bool)
        mask[20:70, 20:60] = True
        mask[30:80, 100:140] = True  # disconnected part, seam-joined
        holed = np.zeros((120, 200), bool)
        holed[15:105, 150:195] = True
        holed[45:75, 165:180] = False
        return [
            {"class_id": 0, "score": 0.9, "box": [20.0, 20.0, 140.0, 80.0],
             "mask": mask},
            {"class_id": 1, "score": 0.85, "box": [150.0, 15.0, 195.0, 105.0],
             "mask": holed},
        ]

    out = tmp_path / "out"
    report = annotate([folder], ["obj", "ring"], out, predict, "yolo-seg")
    assert report["polygon_conversion"]["merged_instances"] == 2
    assert report["polygon_conversion"]["hole_instances"] == 2
    result = gate.gate_dataset(out, "yolo-seg")
    print("\n".join(gate.describe(result)))
    assert result["blocking"] == []
    assert [i["rule"] for i in result["excused"]] == ["split-leakage"]
