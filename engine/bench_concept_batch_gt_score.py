"""Local half of the concept-batch GT quality gate: workload + scoring.

No GPU, no billing. Two steps:

    # once, from COCO annotations (generates the committed workload)
    python bench_concept_batch_gt_score.py workload \
        instances_val2017.json ../benchmarks/concept-batch-gt-workload.json

    # after bench_concept_batch_gt_modal.py returns raw predictions
    python bench_concept_batch_gt_score.py score \
        instances_val2017.json ../benchmarks/concept-batch-gt-workload.json \
        /tmp/concept-batch-gt-raw.json \
        ../benchmarks/results/YYYY-MM-DD-concept-batch-gt-gate.json

Workload: quality benchmark's 50 images (seed 42, benchmarks/quality.py
sampling, GT category prompts) + the 6 densest val2017 images from
round 1 as a separate subset. Dense images present up to 13
categories; prompts cap at 10 (the API regime under test), chosen by
GT instance count descending, category name tie-break. Only GT
instances of prompted categories are scored, declared per item.

Scoring: greedy mask-IoU >= 0.5 within category (quality.py
methodology), per arm, sample and dense subsets separate, paired
per-image bootstrap, divergence examples. Margins in
bench_concept_batch_analysis.GATE_GT, declared before running.
"""

import json
import random
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "benchmarks"))

from bench_concept_batch_analysis import (  # noqa: E402
    _arm_metrics, divergence_examples, gt_gate_verdict, paired_bootstrap,
    score_image, summarize_latencies)
from quality import decode_rle, gt_mask, load_gt  # noqa: E402

SEED = 42
SAMPLE_N = 50
MAX_CONCEPTS = 10
DENSE_IDS = [435081, 470924, 18380, 303566, 31296, 36494]


def _item(cats, images, anns, image_id, subset):
    counts = Counter(cats[a["category_id"]] for a in anns[image_id])
    present = sorted(counts)
    prompted = sorted(present, key=lambda c: (-counts[c], c))[:MAX_CONCEPTS]
    # Prompt order alphabetical, as the quality benchmark prompts, so
    # class_id mapping is stable and declared.
    prompted = sorted(prompted)
    return {
        "id": image_id, "url": images[image_id]["coco_url"],
        "subset": subset, "concepts": prompted,
        "concepts_present": present,
        "gt_instances_total": len(anns[image_id]),
        "gt_instances_prompted": sum(counts[c] for c in prompted),
    }


def build_workload(gt_path):
    cats, images, anns = load_gt(gt_path)
    eligible = sorted(i for i in images if anns[i])
    chosen = random.Random(SEED).sample(eligible, SAMPLE_N)
    items = [_item(cats, images, anns, i, "sample50") for i in chosen]
    items += [_item(cats, images, anns, i, "dense6") for i in DENSE_IDS]
    return {
        "dataset": "COCO val2017",
        "sample": "50 images, random.Random(42) over images with >=1 "
                  "non-crowd polygon instance (benchmarks/quality.py)",
        "dense": "6 densest val2017 images by instance annotation count "
                 "(round-1 criterion), reported separately",
        "prompt_cap": MAX_CONCEPTS,
        "prompt_selection": "GT categories present, capped at 10 by GT "
                            "instance count desc, name tie-break; only "
                            "prompted-category GT instances scored",
        "items": items,
    }


def score(gt_path, workload, raw):
    cats, images, anns = load_gt(gt_path)
    items = workload["items"]
    arms_raw = raw["arms"]
    if not arms_raw:
        raise SystemExit("raw record has no arms (aborted or failed); "
                         "nothing to score, do not re-run")

    gt_per_image, gt_categories = [], []
    for item in items:
        info = images[item["id"]]
        prompted = set(item["concepts"])
        gt = [(cats[a["category_id"]], gt_mask(a, info["height"],
                                               info["width"]))
              for a in anns[item["id"]]
              if cats[a["category_id"]] in prompted]
        gt_per_image.append(gt)
        gt_categories.append([cat for cat, _ in gt])

    per_arm, pred_categories, latencies = {}, {}, {}
    for arm, per_item in arms_raw.items():
        by_id = {entry["id"]: entry for entry in per_item}
        scored, preds_all, lat = [], [], []
        for item, gt in zip(items, gt_per_image):
            entry = by_id[item["id"]]
            preds = [(item["concepts"][d["class_id"]],
                      decode_rle(d["mask"]), d["score"])
                     for d in entry["detections"]]
            preds_all.append(preds)
            scored.append(score_image(gt, preds))
            lat.append(entry["seconds"] * 1000)
        per_arm[arm] = scored
        pred_categories[arm] = preds_all
        latencies[arm] = lat

    subsets = {}
    for subset in ("sample50", "dense6"):
        idx = [i for i, item in enumerate(items) if item["subset"] == subset]
        subsets[subset] = {
            arm: _arm_metrics([per_arm[arm][i] for i in idx])
            for arm in per_arm}
        subsets[subset]["latency_per_frame"] = {
            arm: summarize_latencies([latencies[arm][i] for i in idx])
            for arm in per_arm}

    sample_idx = [i for i, item in enumerate(items)
                  if item["subset"] == "sample50"]
    verdict = gt_gate_verdict(
        subsets["sample50"]["serial"], subsets["sample50"]["batched_adaptive"],
        subsets["dense6"]["serial"], subsets["dense6"]["batched_adaptive"])
    per_image_diffs = []
    for i in sample_idx:
        s, b = per_arm["serial"][i], per_arm["batched_adaptive"][i]
        if (s["tp"], s["fp"], s["fn"]) != (b["tp"], b["fp"], b["fn"]):
            per_image_diffs.append({
                "image_id": items[i]["id"],
                "concepts": len(items[i]["concepts"]),
                "serial": {k: s[k] for k in ("tp", "fp", "fn")},
                "batched": {k: b[k] for k in ("tp", "fp", "fn")}})
    concept_counts = Counter(len(i["concepts"]) for i in items)
    record = {key: raw[key] for key in
              ("operation", "measured", "code", "environment", "workload",
               "caveats")}
    record["metrics"] = {
        **raw["metrics"],
        "concept_count_distribution": {
            str(n): concept_counts[n] for n in sorted(concept_counts)},
        "subsets": subsets,
        "verdict": verdict,
        "bootstrap_paired_per_image_sample50": paired_bootstrap(
            [per_arm["serial"][i] for i in sample_idx],
            [per_arm["batched_adaptive"][i] for i in sample_idx]),
        "per_image_count_diffs_sample50": per_image_diffs,
        "divergences": divergence_examples(
            items, per_arm["serial"], per_arm["batched_adaptive"],
            gt_categories, {"serial": pred_categories["serial"],
                            "batched": pred_categories["batched_adaptive"]}),
        "equivalence_gate2": "failed in round 2, stays recorded as failed; "
                             "this GT gate does not relax it",
    }
    return record


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "workload":
        workload = build_workload(sys.argv[2])
        Path(sys.argv[3]).write_text(json.dumps(workload, indent=1) + "\n")
        items = workload["items"]
        print(f"{len(items)} items, "
              f"{sum(len(i['concepts']) for i in items)} prompts, "
              f"sample GT prompted "
              f"{sum(i['gt_instances_prompted'] for i in items if i['subset'] == 'sample50')}, "
              f"dense GT prompted "
              f"{sum(i['gt_instances_prompted'] for i in items if i['subset'] == 'dense6')}")
    elif mode == "score":
        workload = json.loads(Path(sys.argv[3]).read_text())
        raw = json.loads(Path(sys.argv[4]).read_text())
        record = score(sys.argv[2], workload, raw)
        Path(sys.argv[5]).write_text(json.dumps(record, indent=2) + "\n")
        print(json.dumps(record["metrics"]["verdict"], indent=2))
    else:
        raise SystemExit("mode must be workload or score")
