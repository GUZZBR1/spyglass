"""Input -> validation -> frame selection -> model -> export."""

import os
import queue
import threading
import time
from collections import deque
from pathlib import Path
from typing import NamedTuple

from PIL import Image, ImageOps

from . import frames

MAX_CONCEPTS = 10
MAX_FRAMES = 5000
DEFAULT_PREFETCH = 32
MODEL_SIZE = 1008  # Sam3Processor's resolution


class ModelInput(NamedTuple):
    """One frame already resized exactly as the model's own transform would resize it.

    `pixels` is a uint8 HWC array, `width`/`height` are the original image's size (the
    coordinates annotations use). Predictors that set `prepared_input = True` receive
    this instead of the PIL image, so the resize and normalisation happen on a decode
    thread while the GPU is busy with the previous frame, not while it waits.
    """

    pixels: object
    width: int
    height: int


def clean_concepts(concepts):
    cleaned = [c.strip() for c in concepts if c.strip()]
    if not 0 < len(cleaned) <= MAX_CONCEPTS:
        raise frames.InputError(f"give between 1 and {MAX_CONCEPTS} concepts")
    if len(set(cleaned)) != len(cleaned) or any(len(c) > 100 or not c.isprintable() for c in cleaned):
        raise frames.InputError("concepts must be distinct, printable and at most 100 characters")
    return cleaned


def prefetch_depth():
    """Frames decoded ahead of the model, so the GPU never waits on ffmpeg, disk or JPEG.

    Each queued frame holds a 1008x1008 model input (about 3 MB), so depth is bounded:
    an explicit SPYGLASS_PREFETCH wins, then the CPU count (ffmpeg uses every core while
    it extracts), capped at DEFAULT_PREFETCH. 0 or 1 turns pipelining off.
    """
    raw = os.environ.get("SPYGLASS_PREFETCH", "").strip()
    if raw:
        try:
            return max(0, int(raw))
        except ValueError:
            pass
    return min(DEFAULT_PREFETCH, os.cpu_count() or 1)


def _resize_hwc(image):
    """The processor's own transform, up to the normalisation: uint8 RGB HWC at 1008x1008.

    The processor does `v2.Resize([1008, 1008], antialias=True)` in float, then scales to
    [-1, 1]; only the resize depends on the frame. Doing it here, on the decode threads,
    keeps it off the GPU's critical path, and keeping the result uint8 keeps a queued
    frame at 3 MB. Pillow's bilinear filter is the fallback when torchvision is not
    importable: it scales its filter for downscaling too, so it antialiases as well.
    """
    try:
        from torchvision.transforms import v2

        return v2.functional.resize(v2.functional.to_image(image), [MODEL_SIZE, MODEL_SIZE],
                                    antialias=True).permute(1, 2, 0).numpy()
    except Exception:
        import numpy as np

        return np.asarray(image.resize((MODEL_SIZE, MODEL_SIZE), Image.Resampling.BILINEAR))


def _prepared(path, with_model_input):
    """(original RGB image, ModelInput or None) for one selected frame."""
    with Image.open(path) as opened:
        # Upright, as the camera meant it. Coordinates refer to the pixels exactly as saved later.
        image = ImageOps.exif_transpose(opened).convert("RGB")
    if not with_model_input:
        return image, None
    return image, ModelInput(_resize_hwc(image), *image.size)


def _prefetch(selected, depth, with_model_input):
    """Decode frames ahead of the inference loop, in order, on a few threads.

    Yields one slot per selected frame: [ready event, value, error], in the same order
    as `selected`, so a failed frame is reported exactly where the sequential loop
    would report it. Bounded: producers block while `depth` slots are unconsumed, so
    memory stays flat however long the job is.
    """
    slots = deque()
    done = object()
    work = queue.Queue()

    def produce():
        while True:
            job = work.get()
            if job is done:
                return
            path, slot = job
            try:
                slot[1] = _prepared(path, with_model_input)
            except BaseException as error:  # reported at the frame's own position, like a sequential read
                slot[2] = error
            slot[0].set()

    threads = [threading.Thread(target=produce, name=f"spyglass-decode-{i}", daemon=True)
               for i in range(max(1, min(depth, 4)))]
    for thread in threads:
        thread.start()
    try:
        next_to_start, next_to_yield = 0, 0
        while next_to_yield < len(selected):
            while next_to_start < len(selected) and next_to_start - next_to_yield < depth:
                slot = [threading.Event(), None, None]
                work.put((selected[next_to_start][0], slot))
                slots.append(slot)
                next_to_start += 1
            slot = slots.popleft()
            slot[0].wait()
            yield slot
            next_to_yield += 1
    finally:
        for _ in threads:
            work.put(done)


def annotate(inputs, concepts, output, predict, fmt="coco", max_frames=500, interval=None, dedup=None, selection=None,
             prefetch=None):
    """predict(image, concepts) -> detections. Returns the report.

    Frames are decoded and prepared on worker threads while the previous frame runs
    through `predict`, so video extraction, JPEG decoding, resizing and inference
    overlap instead of taking turns. Outputs are identical to annotating one frame at
    a time: same frames, same pixels to the model, same order, same error reporting.
    Predictors that declare `prepared_input = True` receive a `ModelInput`.
    """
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
        prepared_input = bool(getattr(predict, "prepared_input", False))
        depth = prefetch if prefetch is not None else prefetch_depth()
        frames_in_order = (_prefetch(selected, depth, prepared_input) if depth > 1
                           else _sequential(selected, prepared_input))
        for number, ((path, source, source_index, timestamp), slot) in enumerate(zip(selected, frames_in_order)):
            name = f"{number:06d}"
            _, value, decoding_error = slot
            try:
                if decoding_error is not None:
                    raise decoding_error
                image, model_input = value
                before = time.monotonic()
                detections = predict(model_input if prepared_input else image, concepts)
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


def _sequential(selected, with_model_input):
    """The no-prefetch path: decode in the loop, exactly as before pipelining."""
    for path, *_ in selected:
        try:
            value = _prepared(path, with_model_input)
        except BaseException as error:  # same reporting as the prefetch path
            yield (None, None, error)
            continue
        yield (None, value, None)
