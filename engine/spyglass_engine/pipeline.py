"""Input -> validation -> frame selection -> model -> export."""

import time
from pathlib import Path

from PIL import Image, ImageOps

from . import frames

MAX_CONCEPTS = 10
MAX_FRAMES = 5000


def clean_concepts(concepts):
    cleaned = [c.strip() for c in concepts if c.strip()]
    if not 0 < len(cleaned) <= MAX_CONCEPTS:
        raise frames.InputError(f"give between 1 and {MAX_CONCEPTS} concepts")
    if len(set(cleaned)) != len(cleaned) or any(len(c) > 100 or not c.isprintable() for c in cleaned):
        raise frames.InputError("concepts must be distinct, printable and at most 100 characters")
    return cleaned


def annotate(inputs, concepts, output, predict, fmt="coco", max_frames=500, interval=None, dedup=None, selection=None):
    """predict(image, concepts) -> detections. Returns the report."""
    from . import export  # lazy: export needs cv2/pycocotools, discovery does not

    started = time.monotonic()
    concepts = clean_concepts(concepts)
    if fmt not in export.FORMATS:
        raise frames.InputError(f"format must be one of {', '.join(export.FORMATS)}")
    if not 0 < max_frames <= MAX_FRAMES:
        raise frames.InputError(f"max_frames must be between 1 and {MAX_FRAMES}")
    if interval is not None and interval <= 0:
        raise frames.InputError("interval must be positive")
    output = Path(output)
    if output.exists() and any(output.iterdir()):
        raise frames.InputError(f"output directory is not empty: {output}")

    # Callers that need to inspect/transform selected frames (e.g. remote inference) can pass
    # the same selection through, avoiding a second video probe and decode pass.
    selected, failures, duplicates, workdir = selection or frames.select(inputs, max_frames, interval, dedup)
    with workdir:
        if not selected:
            raise frames.InputError(f"no usable input: {failures}")
        (output / "images").mkdir(parents=True, exist_ok=True)
        if fmt != "coco":
            (output / "labels").mkdir(exist_ok=True)
        records, entries, empty, lossy = [], [], [], 0
        counts = dict.fromkeys(concepts, 0)
        inference_seconds = 0.0
        for number, (path, source, source_index, timestamp) in enumerate(selected):
            name = f"{number:06d}"
            try:
                with Image.open(path) as opened:
                    # Upright, as the camera meant it. Coordinates refer to the pixels exactly as saved here.
                    image = ImageOps.exif_transpose(opened).convert("RGB")
                before = time.monotonic()
                detections = predict(image, concepts)
                inference_seconds += time.monotonic() - before
            except Exception as error:  # one bad frame must not silently sink or pass the whole job
                failures.append({"source": source, "timestamp": timestamp, "error": f"{type(error).__name__}: {error}"})
                continue
            image.save(output / "images" / f"{name}.jpg", quality=95)
            width, height = image.size
            if fmt != "coco":
                lines, dropped = export.yolo_lines(detections, width, height, fmt == "yolo-seg")
                lossy += dropped
                (output / "labels" / f"{name}.txt").write_text("".join(line + "\n" for line in lines))
            records.append((f"images/{name}.jpg", width, height, detections))
            entries.append({"image": f"images/{name}.jpg", "source": source, "source_index": source_index,
                            "timestamp": timestamp, "width": width, "height": height,
                            "objects": [{"class_id": d["class_id"], "score": d["score"], "box_xyxy": d["box"]}
                                        for d in detections]})
            if not detections:
                empty.append(f"images/{name}.jpg")
            for d in detections:
                counts[concepts[d["class_id"]]] += 1

    if not records:
        raise RuntimeError(f"every frame failed: {failures}")
    if fmt == "coco":
        export.write_json(output / "annotations.json", export.coco(concepts, records))
    else:
        # A single set: splitting near-identical video frames would leak between train and test.
        names = "".join(f"  {i}: {export.json.dumps(c)}\n" for i, c in enumerate(concepts))
        (output / "data.yaml").write_text(f"train: images\nval: images\nnames:\n{names}")

    info = getattr(predict, "info", {})
    export.write_json(output / "manifest.json", {
        "classes": concepts, "format": fmt, "model": info,
        "settings": {"max_frames": max_frames, "interval": interval, "dedup_threshold": dedup},
        "annotation_origin": "model, not human reviewed", "images": entries})
    report = {
        "images": len(records), "objects": sum(counts.values()), "objects_per_class": counts,
        "images_without_detections": empty, "failures": failures, "near_duplicates_removed": duplicates,
        "seconds_total": round(time.monotonic() - started, 2), "seconds_inference": round(inference_seconds, 2),
        "device": info.get("device"),
        "limitations": [
            "Annotations come from a model and were not reviewed by a person.",
            "No detection does not prove an object is absent.",
            "Each frame is annotated on its own; objects are not tracked across frames.",
            "data.yaml uses the same images for train and val; split by source before evaluating.",
        ] + ([f"{lossy} instances lost parts or were skipped in polygon export."] if lossy else []),
    }
    export.write_json(output / "report.json", report)
    return report
