"""Turn detections into COCO, YOLO detection or YOLO segmentation datasets."""

import json

import cv2
import numpy as np
from pycocotools import mask as coco_mask

FORMATS = ("coco", "yolo", "yolo-seg")


def polygon(mask):
    """Largest outer contour as [x1, y1, x2, y2, ...], plus how many other parts were left out."""
    contours, _ = cv2.findContours(mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    contours = [c for c in contours if len(c) >= 3]
    if not contours:
        return None, 0
    return max(contours, key=cv2.contourArea).reshape(-1).tolist(), len(contours) - 1


def rle(mask):
    encoded = coco_mask.encode(np.asfortranarray(mask.astype(np.uint8)))
    encoded["counts"] = encoded["counts"].decode("ascii")
    return encoded


def yolo_lines(detections, width, height, segmentation):
    """YOLO label lines with coordinates normalised to 0-1. Returns (lines, written, lossy_instances).

    `written` holds the detections that produced a line: YOLO-seg skips a mask without a
    valid polygon, and everything that describes the dataset must skip it too."""
    lines, written, lossy = [], [], 0
    clamp = lambda v: min(1.0, max(0.0, v))
    for d in detections:
        if segmentation:
            points, dropped = polygon(d["mask"])
            if points is None:
                lossy += 1
                continue
            lossy += dropped > 0
            values = [clamp(v / (width if i % 2 == 0 else height)) for i, v in enumerate(points)]
        else:
            x0, y0, x1, y1 = d["box"]
            values = [clamp((x0 + x1) / 2 / width), clamp((y0 + y1) / 2 / height),
                      clamp((x1 - x0) / width), clamp((y1 - y0) / height)]
        lines.append(" ".join([str(d["class_id"]), *(f"{v:.6f}" for v in values)]))
        written.append(d)
    return lines, written, lossy


def coco(classes, records):
    """records: [(file_name, width, height, detections)]. Masks are stored losslessly as RLE."""
    out = {"images": [], "annotations": [],
           "categories": [{"id": i + 1, "name": name} for i, name in enumerate(classes)]}
    for image_id, (file_name, width, height, detections) in enumerate(records, 1):
        out["images"].append({"id": image_id, "file_name": file_name, "width": width, "height": height})
        for d in detections:
            x0, y0, x1, y1 = d["box"]
            out["annotations"].append({
                "id": len(out["annotations"]) + 1, "image_id": image_id, "category_id": d["class_id"] + 1,
                "bbox": [x0, y0, x1 - x0, y1 - y0], "segmentation": rle(d["mask"]),
                "area": int(d["mask"].sum()), "iscrowd": 0, "score": d["score"]})
    return out


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")
