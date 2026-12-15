"""External validation of Spyglass exports with labelint, run in CI only.

labelint (https://github.com/lehuuchinh/labelint-rust, MIT/Apache-2.0) is a
complementary, independent checker -- never an engine dependency, never
required of clients, and not a replacement for Spyglass's own frame dedup or
for splitting by source. Its value is independence: our own validator can
share the exporter's wrong assumptions, an outside tool cannot.

This module generates COCO / YOLO / YOLO-seg fixtures through the real export
path (`pipeline.annotate` with a fake predictor, as the engine tests do),
runs the pinned labelint over them, and applies the severity policy below to
its JSON report. Fixtures are generated in a temp directory, never committed.

Severity policy
---------------
Blocking (CI fails): every labelint error, plus warnings that mean the
delivery itself is malformed for Spyglass (see BLOCKING_RULES), plus any
warning/note this policy does not know -- the version is pinned, so an
unknown rule means the fixture or the tool changed and a human should look.

Quality warnings (printed, never blocking): duplicate-box,
conflicting-labels, tiny-box, unused-class, empty-label, duplicate-image,
extreme-aspect-ratio. These describe model output, not a broken file.
conflicting-labels in particular is expected when subtype concepts such as
"city bus" and "bus" are both selected; keeping them separate is a
deliberate product decision, so it must not fail CI.

Known exceptions (excused only in the exact shape documented)
--------------------------------------------------------------
1. split-leakage: Spyglass delivers a single unsplit set. data.yaml points
   train and val at the same images directory on purpose, and report.json
   warns to split by source before evaluating. The exception applies only
   when data.yaml really has train == val == the same directory AND the
   labelint message is exactly that same-directory finding. A copy leaking
   between two distinct splits still blocks.
2. area-mismatch (COCO): Spyglass `area` is the mask area in pixels, from
   the RLE segmentation, not bbox width x height; labelint's rule assumes
   detection boxes. The exception applies only after our own check below
   has verified, for every annotation, that `area` equals the decoded RLE
   mask area. If that check fails, the gate fails -- the exception is
   covered by an internal check with teeth, not silenced.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# labelint exit codes: 0 no errors, 1 errors found, 2 dataset unreadable.
# The gate parses the JSON report and applies its own policy, so exit 1 is
# expected on a raw YOLO delivery (the split-leakage exception above).
PINNED_LABELINT = "0.15.0"

QUALITY_RULES = {
    "duplicate-box",
    "conflicting-labels",
    "tiny-box",
    "unused-class",
    "empty-label",
    "duplicate-image",
    "extreme-aspect-ratio",
}

# Warnings in labelint that are structural defects in a Spyglass delivery:
# the exporter writes a label file for every image (empty when nothing was
# found), so a missing label file means the delivery lost a file.
BLOCKING_RULES = {"missing-label"}

# The exact same-directory finding, e.g.:
# split `val` is the same as split `train` (`.../images`): all 3 of its
# images are in both splits
_UNSPLIT_LEAKAGE = re.compile(
    r"^split `val` is the same as split `train` \(`(?P<dir>.+)`\): "
    r"all (?P<count>\d+) of its images are in both splits$"
)


def labelint_binary():
    """The labelint executable: $LABELINT_BIN, else `labelint` on PATH."""
    return os.environ.get("LABELINT_BIN") or shutil.which("labelint")


def run_labelint(target):
    """Run labelint --deep with JSON output; return (exit_code, report)."""
    binary = labelint_binary()
    if not binary:
        raise RuntimeError("labelint not found; install the pinned version "
                           f"(pip install labelint=={PINNED_LABELINT}) or set LABELINT_BIN")
    proc = subprocess.run(
        [binary, "lint", str(target), "--deep", "--output", "json"],
        capture_output=True, text=True, timeout=300)
    if proc.returncode not in (0, 1) or not proc.stdout.strip():
        raise RuntimeError(f"labelint could not read {target} "
                           f"(exit {proc.returncode}): {proc.stderr.strip()}")
    return proc.returncode, json.loads(proc.stdout)


def unsplit_images_dir(dataset):
    """The shared train/val directory if data.yaml is the known unsplit
    shape (train and val the same directory), else None."""
    yaml = Path(dataset) / "data.yaml"
    if not yaml.exists():
        return None
    splits = {}
    for line in yaml.read_text().splitlines():
        match = re.match(r"^(train|val):\s*(\S+)\s*$", line)
        if match:
            splits[match.group(1)] = match.group(2)
    if set(splits) != {"train", "val"} or splits["train"] != splits["val"]:
        return None
    return (Path(dataset) / splits["train"]).resolve()


def verify_coco_area(annotations_json):
    """Our own check behind the area-mismatch exception: every COCO
    annotation's `area` must equal its decoded RLE mask area in pixels.
    Returns the number of annotations verified; raises AssertionError."""
    from pycocotools import mask as coco_mask

    data = json.loads(Path(annotations_json).read_text())
    for ann in data["annotations"]:
        seg = ann["segmentation"]
        assert isinstance(seg, dict) and "counts" in seg, \
            f"annotation {ann['id']}: segmentation is not RLE"
        decoded = coco_mask.decode(
            {"size": seg["size"], "counts": seg["counts"].encode("ascii")})
        actual = int(decoded.sum())
        assert ann["area"] == actual, \
            f"annotation {ann['id']}: area {ann['area']} != RLE mask area {actual}"
    return len(data["annotations"])


def evaluate(report, *, unsplit_dir=None, coco_area_verified=False):
    """Apply the severity policy to a labelint JSON report.

    Returns (blocking, excused, quality): three lists of issue dicts.
    `unsplit_dir` is the verified shared train/val directory (see
    unsplit_images_dir) or None; `coco_area_verified` says our own RLE area
    check passed for this dataset. The two known exceptions are excused
    only under those conditions.
    """
    blocking, excused, quality = [], [], []
    for issue in report["issues"]:
        rule = issue["rule"]
        if rule == "split-leakage" and unsplit_dir is not None:
            match = _UNSPLIT_LEAKAGE.match(issue["message"])
            if match and Path(match.group("dir")).resolve() == Path(unsplit_dir).resolve() \
                    and int(match.group("count")) == report["summary"]["images"]:
                excused.append(issue)
                continue
        if rule == "area-mismatch" and coco_area_verified:
            excused.append(issue)
            continue
        if issue["severity"] == "error" or rule in BLOCKING_RULES \
                or rule not in QUALITY_RULES:
            blocking.append(issue)
        else:
            quality.append(issue)
    return blocking, excused, quality


def gate_dataset(dataset, fmt):
    """Validate one exported dataset directory. Returns a result dict with
    blocking/excused/quality issue lists; raises if labelint cannot run or
    the internal COCO area check fails."""
    dataset = Path(dataset)
    if fmt == "coco":
        verify_coco_area(dataset / "annotations.json")
        _, report = run_labelint(dataset / "annotations.json")
        blocking, excused, quality = evaluate(report, coco_area_verified=True)
    else:
        _, report = run_labelint(dataset / "data.yaml")
        blocking, excused, quality = evaluate(
            report, unsplit_dir=unsplit_images_dir(dataset))
    return {"format": fmt, "summary": report["summary"],
            "blocking": blocking, "excused": excused, "quality": quality}


def _fake_predictor(image, concepts):
    """Deterministic detections, including an L-shaped mask whose area
    (468 px) is far below its bbox (44x40) -- the shape that exercises the
    COCO area-mismatch exception on every run."""
    import numpy as np

    width, height = image.size
    ell = np.zeros((height, width), bool)
    ell[10:16, 20:64] = True
    ell[10:50, 20:26] = True
    rect = np.zeros((height, width), bool)
    rect[55:70, 60:85] = True
    return [
        {"class_id": 0, "score": 0.9, "box": [20.0, 10.0, 64.0, 50.0], "mask": ell},
        {"class_id": 1, "score": 0.8, "box": [60.0, 55.0, 85.0, 70.0], "mask": rect},
    ]


def make_fixture(root, fmt):
    """Export one dataset through the real pipeline with a fake predictor.
    Input frames are visually distinct so --deep duplicate detection stays
    quiet on a valid delivery. Returns the dataset directory."""
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from PIL import Image, ImageDraw

    from spyglass_engine.pipeline import annotate

    root = Path(root)
    source = root / f"in-{fmt}"
    source.mkdir(parents=True)
    for index, base in enumerate([(200, 30, 30), (30, 200, 30), (30, 30, 200)]):
        image = Image.new("RGB", (100, 80), base)
        draw = ImageDraw.Draw(image)
        for x in range(0, 100, 10 + index * 3):
            draw.line([(x, 0), (x, 80)], fill=(255, 255, 255))
        image.save(source / f"{index}.png")
    out = root / fmt
    annotate([source], ["hand", "screwdriver"], out, _fake_predictor, fmt)
    return out


def verify_fixture(dataset, fmt, result):
    """Check deterministic fixture output independently of dataset quality policy.

    Empty labels are valid for arbitrary deliveries, but this predictor supplies
    two detections for each of three frames. YOLO segmentation rows must contain
    polygon coordinates, not detection boxes.
    """
    summary = result["summary"]
    if summary["images"] != 3 or summary["annotations"] != 6:
        raise ValueError(f"{fmt}: expected 3 images and 6 annotations, got "
                         f"{summary['images']} images and {summary['annotations']} annotations")
    if result["quality"]:
        raise ValueError(f"{fmt}: fixture has unexpected quality findings: "
                         f"{[issue['rule'] for issue in result['quality']]}")
    if fmt == "coco":
        data = json.loads((Path(dataset) / "annotations.json").read_text())
        expected_boxes = {1: [20, 10, 44, 40], 2: [60, 55, 25, 15]}
        for image in data["images"]:
            annotations = [ann for ann in data["annotations"] if ann["image_id"] == image["id"]]
            if sorted(ann["category_id"] for ann in annotations) != [1, 2]:
                raise ValueError("coco: expected one annotation per fixture class on each image")
            for ann in annotations:
                if ann["bbox"] != expected_boxes[ann["category_id"]]:
                    raise ValueError(f"coco: unexpected fixture bbox for annotation {ann['id']}")
    if fmt in ("yolo", "yolo-seg"):
        for index in range(3):
            path = Path(dataset) / "labels" / f"{index:06d}.txt"
            rows = [line.split() for line in path.read_text().splitlines() if line.strip()]
            if len(rows) != 2 or sorted(row[0] for row in rows) != ["0", "1"]:
                raise ValueError(f"{fmt}: expected one label per fixture class in {path}")
            for row in rows:
                coordinates = len(row) - 1
                if fmt == "yolo-seg" and (coordinates < 6 or coordinates % 2):
                    raise ValueError(f"{fmt}: expected polygon coordinates in {path}")
                if fmt == "yolo-seg" and row[0] == "0" and coordinates <= 8:
                    raise ValueError(f"{fmt}: expected L-shaped fixture polygon in {path}")
                if fmt == "yolo" and coordinates != 4:
                    raise ValueError(f"{fmt}: expected bounding box coordinates in {path}")


def describe(result):
    lines = [f"{result['format']}: {result['summary']['images']} images, "
             f"{result['summary']['annotations']} annotations, "
             f"{len(result['blocking'])} blocking, "
             f"{len(result['excused'])} excused (known exceptions), "
             f"{len(result['quality'])} quality warnings"]
    for kind in ("blocking", "excused", "quality"):
        for issue in result[kind]:
            lines.append(f"  {kind}: {issue['severity']}[{issue['rule']}] {issue['message']}")
    return lines


def main():
    binary = labelint_binary()
    if not binary:
        print(f"labelint not found; pip install labelint=={PINNED_LABELINT}",
              file=sys.stderr)
        return 2
    version = subprocess.run([binary, "--version"], capture_output=True,
                             text=True, timeout=30).stdout.strip()
    print(f"external validator: {version} (pinned {PINNED_LABELINT})")
    if PINNED_LABELINT not in version:
        print(f"warning: labelint version {version!r} is not the pinned "
              f"{PINNED_LABELINT}; CI installs the pin", file=sys.stderr)
    failed = False
    with tempfile.TemporaryDirectory(prefix="spyglass-labelint-") as tmp:
        for fmt in ("coco", "yolo", "yolo-seg"):
            dataset = make_fixture(tmp, fmt)
            result = gate_dataset(dataset, fmt)
            verify_fixture(dataset, fmt, result)
            print("\n".join(describe(result)))
            failed = failed or bool(result["blocking"])
    if failed:
        print("labelint gate: BLOCKING issues in a Spyglass export", file=sys.stderr)
        return 1
    print("labelint gate: exports pass (known exceptions excused, "
          "quality warnings above do not block)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
