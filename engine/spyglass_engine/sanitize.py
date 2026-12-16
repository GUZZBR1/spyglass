"""Deterministic sanitization of model detections, before export.

One structurally invalid annotation must not sink a whole job, and must
never be silently repaired either: it is dropped as-is and recorded
(reason, class, image). What survives is exported untouched — no
coordinate, mask or score is ever corrected here. Corruption of the
written artifact itself is a different family and stays the strict
read-only validator's job (validate.py), which still blocks delivery.

Any image that lost detections here is potentially incomplete — all of
them (never a genuine negative) or only some (the survivors may not be
the whole picture) — and the caller flags it as such.
"""

import math
from collections import Counter

_MAX_DROP_RECORDS = 500


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _mask_nonempty(mask, width, height):
    """True/False for foreground presence, None when not a usable bitmap.

    any() short-circuits on the first foreground pixel, so a healthy mask
    does not cost a full bitmap scan per detection."""
    shape = getattr(mask, "shape", None)
    if shape is None or tuple(shape) != (height, width):
        return None
    try:
        return bool(mask.any())
    except Exception:
        return None


def _drop_reason(detection, classes, width, height, fmt, polygon_fn):
    """Why this detection cannot be exported as-is, or None when it can."""
    if not isinstance(detection, dict):
        return "invalid_detection"
    class_id = detection.get("class_id")
    if not _is_int(class_id) or not 0 <= class_id < len(classes):
        return "invalid_class_id"
    score = detection.get("score")
    if not _is_number(score) or not 0 <= score <= 1:
        return "invalid_score"
    box = detection.get("box")
    if not (isinstance(box, list) and len(box) == 4 and all(_is_number(v) for v in box)):
        return "invalid_box"
    x0, y0, x1, y1 = box
    if x1 <= x0 or y1 <= y0:
        return "degenerate_box"
    if x1 <= 0 or y1 <= 0 or x0 >= width or y0 >= height:
        return "box_outside_image"
    nonempty = _mask_nonempty(detection.get("mask"), width, height)
    if nonempty is None:
        return "invalid_mask"
    if not nonempty:
        return "empty_mask"
    if fmt == "yolo-seg" and polygon_fn is not None:
        # The exact polygon the exporter will write, from the full mask.
        # A box-crop shortcut diverges when the mask extends past the box
        # (a valid fragment outside, an invalid one inside, or the
        # reverse), so correctness wins over the saved pixels.
        points, _dropped_parts = polygon_fn(detection["mask"])
        if points is None or len(points) < 6:
            return "invalid_polygon"
        pairs = list(zip(points[0::2], points[1::2], strict=True))
        if len(set(pairs)) < 3:
            return "invalid_polygon"
        area2 = abs(sum(a * d - c * b for (a, b), (c, d)
                        in zip(pairs, pairs[1:] + pairs[:1], strict=True)))
        if area2 == 0:
            return "invalid_polygon"
    return None


class Sanitizer:
    """Accumulates drops across a job and renders the report block."""

    def __init__(self, classes):
        self.classes = list(classes)
        self.dropped_total = 0
        self.by_reason = Counter()
        self.by_class = Counter()
        self._records = Counter()  # (image, class_id, reason) -> count
        self.emptied_images = []
        self.incomplete_images = []

    def sanitize(self, detections, image_name, width, height, fmt, polygon_fn=None):
        """Surviving detections, untouched; invalid ones recorded as drops."""
        kept = []
        dropped_here = 0
        for detection in detections or []:
            reason = _drop_reason(detection, self.classes, width, height, fmt, polygon_fn)
            if reason is None:
                kept.append(detection)
                continue
            dropped_here += 1
            self.dropped_total += 1
            self.by_reason[reason] += 1
            class_id = detection.get("class_id") if isinstance(detection, dict) else None
            class_name = self.classes[class_id] if _is_int(class_id) \
                and 0 <= class_id < len(self.classes) else None
            self.by_class[class_name] += 1
            self._records[(image_name, class_id if _is_int(class_id) else None,
                           class_name, reason)] += 1
        if dropped_here:
            # Lost some or all detections: potentially incomplete either
            # way. Emptied is the subset that must never pass as a
            # trusted negative.
            self.incomplete_images.append(image_name)
            if not kept and detections:
                self.emptied_images.append(image_name)
        return kept, dropped_here

    def report_block(self, duration_seconds):
        records = [
            {"image": image, "class_id": class_id, "class": class_name,
             "reason": reason, "count": count}
            for (image, class_id, class_name, reason), count
            in sorted(self._records.items(), key=lambda item: (item[0][0], str(item[0][1]), item[0][3]))
        ]
        return {
            "dropped_total": self.dropped_total,
            "dropped_by_reason": dict(sorted(self.by_reason.items())),
            "dropped_by_class": {name: count for name, count
                                 in sorted(self.by_class.items(), key=lambda kv: str(kv[0]))},
            "drops": records[:_MAX_DROP_RECORDS],
            "drops_truncated": len(records) > _MAX_DROP_RECORDS,
            "images_potentially_incomplete": list(self.incomplete_images),
            "images_emptied_by_sanitization": list(self.emptied_images),
            "duration_seconds": round(duration_seconds, 3),
        }
