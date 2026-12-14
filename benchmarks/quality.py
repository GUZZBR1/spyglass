"""Spyglass quality benchmark on COCO val2017.

Methodology (pre-registered, seed fixed):
- Sample: 50 images drawn with random.Random(42) from val2017 images that have
  at least one non-crowd instance with polygon segmentation.
- Annotate: SAM 3 (product pipeline, threshold 0.5) is prompted with the GT
  category names present in each image. Predictions are matched greedily by
  mask IoU within the same category. Recall@IoU>=0.5, mean IoU of matches,
  false positives (unmatched predictions), breakdown by COCO size
  (small <32^2, medium <96^2, large otherwise, by GT mask area).
- Discover: SAMTok + product concept normalization on the first 25 sampled
  images; concept precision/recall against GT category names (exact string
  after lowercasing; synonyms count as misses — stated, not hidden).

Usage:
    python3 quality.py sample instances_val2017.json sample.json
    # run quality_modal.py on Modal to produce pred.json
    python3 quality.py score instances_val2017.json sample.json pred.json
"""

import json
import random
import sys
from collections import defaultdict

import numpy as np
from pycocotools import mask as mask_utils

SEED = 42
SAMPLE_N = 50
DISCOVER_N = 25


def load_gt(path):
    data = json.load(open(path))
    cats = {c["id"]: c["name"] for c in data["categories"]}
    images = {i["id"]: i for i in data["images"]}
    anns = defaultdict(list)
    for a in data["annotations"]:
        if a["iscrowd"] or not isinstance(a["segmentation"], list):
            continue
        anns[a["image_id"]].append(a)
    return cats, images, anns


def sample(gt_path, out_path):
    cats, images, anns = load_gt(gt_path)
    eligible = sorted(i for i in images if anns[i])
    chosen = random.Random(SEED).sample(eligible, SAMPLE_N)
    items = []
    for n, image_id in enumerate(chosen):
        concepts = sorted({cats[a["category_id"]] for a in anns[image_id]})
        items.append({"id": image_id, "url": images[image_id]["coco_url"],
                      "concepts": concepts, "discover": n < DISCOVER_N})
    json.dump(items, open(out_path, "w"), indent=1)
    print(f"{len(items)} images, {sum(len(i['concepts']) for i in items)} concept prompts")


def gt_mask(ann, h, w):
    """GT mask via pycocotools, COCO's own rasterization.

    Pillow polygon fill uses a different border rule (a 2x2 square polygon
    rasterizes to 9 px instead of COCO's 4), which rejects correct
    predictions at the IoU threshold and misbuckets object sizes.
    """
    seg = ann["segmentation"]
    if isinstance(seg, dict):  # RLE annotation
        rle = seg if isinstance(seg["counts"], str) else mask_utils.frPyObjects(seg, h, w)
        return mask_utils.decode(rle).astype(bool)
    rles = mask_utils.frPyObjects(seg, h, w)
    merged = mask_utils.merge(rles) if len(rles) > 1 else rles[0]
    return mask_utils.decode(merged).astype(bool)


def decode_rle(rle):
    """COCO compressed RLE -> bool mask (column-major)."""
    counts, s = [], rle["counts"]
    i = 0
    while i < len(s):
        x, k, more = 0, 0, True
        while more:
            c = ord(s[i]) - 48
            i += 1
            x |= (c & 0x1F) << (5 * k)
            more = c & 0x20
            k += 1
            if not more and c & 0x10:
                x |= -1 << (5 * k)
        if len(counts) > 2:
            x += counts[-2]
        counts.append(x)
    h, w = rle["size"]
    flat = np.zeros(h * w, dtype=bool)
    pos = 0
    for n, run in enumerate(counts):
        if n % 2 == 1:
            flat[pos:pos + run] = True
        pos += run
    return flat.reshape((h, w), order="F")


def size_bucket(area):
    return "small" if area < 32 ** 2 else "medium" if area < 96 ** 2 else "large"


def score(gt_path, sample_path, pred_path):
    cats, images, anns = load_gt(gt_path)
    items = {i["id"]: i for i in json.load(open(sample_path))}
    pred = json.load(open(pred_path))

    stats = {b: {"gt": 0, "matched": 0} for b in ("small", "medium", "large")}
    ious, false_pos, total_pred, total_gt = [], 0, 0, 0
    per_image_seconds = []
    for item in pred["annotate"]["items"]:
        image_id = item["id"]
        info = images[image_id]
        h, w = info["height"], info["width"]
        concepts = items[image_id]["concepts"]
        gt = [(cats[a["category_id"]], gt_mask(a, h, w)) for a in anns[image_id]]
        preds = [(concepts[d["class_id"]], decode_rle(d["mask"])) for d in item["detections"]]
        total_gt += len(gt)
        total_pred += len(preds)
        per_image_seconds.append(item["seconds"])
        pairs = []
        for gi, (gcat, gmask) in enumerate(gt):
            for pi, (pcat, pmask) in enumerate(preds):
                if gcat != pcat:
                    continue
                inter = np.logical_and(gmask, pmask).sum()
                union = np.logical_or(gmask, pmask).sum()
                pairs.append((inter / union if union else 0.0, gi, pi))
        used_g, used_p = set(), set()
        for iou, gi, pi in sorted(pairs, reverse=True):
            if iou < 0.5 or gi in used_g or pi in used_p:
                continue
            used_g.add(gi)
            used_p.add(pi)
            ious.append(float(iou))
        false_pos += len(preds) - len(used_p)
        for gi, (_, gmask) in enumerate(gt):
            bucket = size_bucket(int(gmask.sum()))
            stats[bucket]["gt"] += 1
            stats[bucket]["matched"] += gi in used_g

    discover = {"images": 0, "tp": 0, "pred": 0, "gt": 0, "seconds": []}
    for item in pred["discover"]:
        gt_cats = set(items[item["id"]]["concepts"])
        found = {c.lower() for c in item["concepts"]}
        discover["images"] += 1
        discover["tp"] += len(found & gt_cats)
        discover["pred"] += len(found)
        discover["gt"] += len(gt_cats)
        discover["seconds"].append(item["seconds"])

    def rate(a, b):
        return round(a / b, 4) if b else None

    result = {
        "sample": {"dataset": "COCO val2017", "images": len(items), "seed": SEED,
                   "instances_gt": total_gt, "predictions": total_pred},
        "annotate": {
            "recall_iou50": rate(len(ious), total_gt),
            "mean_iou_matched": round(float(np.mean(ious)), 4) if ious else None,
            "false_positives": false_pos,
            "precision_iou50": rate(len(ious), total_pred),
            "by_size": {b: {"gt": s["gt"], "recall_iou50": rate(s["matched"], s["gt"])}
                        for b, s in stats.items()},
            "seconds_per_image_mean": round(float(np.mean(per_image_seconds)), 3),
            "load_seconds": pred["annotate"]["load_seconds"],
            "model": pred["annotate"]["info"],
        },
        "discover": {
            "images": discover["images"],
            "concept_precision": rate(discover["tp"], discover["pred"]),
            "concept_recall": rate(discover["tp"], discover["gt"]),
            "concepts_predicted": discover["pred"], "concepts_gt": discover["gt"],
            "seconds_per_image_mean": round(float(np.mean(discover["seconds"])), 2) if discover["seconds"] else None,
        },
    }
    print(json.dumps(result, indent=1))
    return result


if __name__ == "__main__":
    if sys.argv[1] == "sample":
        sample(sys.argv[2], sys.argv[3])
    elif sys.argv[1] == "score":
        score(sys.argv[2], sys.argv[3], sys.argv[4])
