"""Pure analysis for the concept-batching A/B: no torch, no Modal, unit-tested.

bench_concept_batch_modal.py collects raw per-frame latencies, VRAM peaks,
stage timings and query-level scores on the GPU; everything derived from
those numbers lives here so it can be validated locally with a fake.
"""

import math

# Modal list prices, Dec 2026, as recorded in benchmarks/latest.json.
GPU_USD_PER_SECOND = 0.000206  # L4
CPU_USD_PER_CORE_SECOND = 0.0000131
CPU_CORES = 8
RATE_USD_PER_SECOND = GPU_USD_PER_SECOND + CPU_CORES * CPU_USD_PER_CORE_SECOND

GATE = {"counts_equal": True, "max_score_diff": 0.01, "min_mask_iou": 0.99}
THRESHOLD = 0.5
BAND = (0.4, 0.6)  # scores near the keep threshold, where bf16 drift can flip


def percentile(values, q):
    """Linear-interpolation percentile (q in 0..100); None on empty input."""
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (len(ordered) - 1) * q / 100
    low = math.floor(rank)
    high = math.ceil(rank)
    if low == high:
        return ordered[int(rank)]
    return ordered[low] + (ordered[high] - ordered[low]) * (rank - low)


def summarize_latencies(latencies_ms):
    """Mean/p50/p95 per frame with the sample size declared.

    p95 from a few dozen frames is noisy (the top 5% is 2-3 frames at
    n=60); the sample size travels with the numbers so nobody reads more
    precision into them than they carry.
    """
    n = len(latencies_ms)
    return {
        "sample_frames": n,
        "mean_ms": round(sum(latencies_ms) / n, 1) if n else None,
        "p50_ms": round(percentile(latencies_ms, 50), 1) if n else None,
        "p95_ms": round(percentile(latencies_ms, 95), 1) if n else None,
        "min_ms": round(min(latencies_ms), 1) if n else None,
        "max_ms": round(max(latencies_ms), 1) if n else None,
    }


def cost_per_1000_frames(mean_ms, fixed_seconds=0.0):
    """Estimated USD per 1000 frames at the recorded Dec 2026 list rates.

    Inference-only by default; pass fixed_seconds (model load + scaledown)
    to also get the figure with one container's fixed cost amortised over
    the 1000 frames. Estimate, not an invoice; memory not included.
    """
    seconds = mean_ms  # mean_ms per frame x 1000 frames / 1000 = seconds
    result = {
        "inference_seconds_per_1000": round(seconds, 1),
        "cost_usd_per_1000_estimate": round(seconds * RATE_USD_PER_SECOND, 4),
        "cost_basis": f"{seconds:.1f} s x (L4 USD {GPU_USD_PER_SECOND}/s + {CPU_CORES} cores x "
                      f"USD {CPU_USD_PER_CORE_SECOND}/core/s) = USD "
                      f"{seconds * RATE_USD_PER_SECOND:.4f}; Modal list prices Dec 2026 "
                      "(benchmarks/latest.json), memory not included, estimate not invoice",
    }
    if fixed_seconds:
        total = seconds + fixed_seconds
        result["with_fixed_cost"] = {
            "fixed_seconds_load_plus_scaledown": round(fixed_seconds, 1),
            "cost_usd_per_1000_estimate": round(total * RATE_USD_PER_SECOND, 4),
        }
    return result


def compare_detections(serial, batched):
    """Detection-level equivalence, paired in output order per image."""
    import numpy as np

    counts_equal = all(len(a) == len(b) for a, b in zip(serial, batched))
    max_score_diff = max_box_diff = 0.0
    min_mask_iou = 1.0
    detections = 0
    for a_list, b_list in zip(serial, batched):
        for a, b in zip(a_list, b_list):
            detections += 1
            max_score_diff = max(max_score_diff, abs(a["score"] - b["score"]))
            max_box_diff = max(max_box_diff,
                               max(abs(x - y) for x, y in zip(a["box"], b["box"])))
            inter = np.logical_and(a["mask"], b["mask"]).sum()
            union = np.logical_or(a["mask"], b["mask"]).sum()
            if union:
                min_mask_iou = min(min_mask_iou, float(inter / union))
    return {"detections_serial": sum(len(a) for a in serial),
            "detections_batched": sum(len(b) for b in batched),
            "counts_equal_per_image": counts_equal,
            "max_score_diff": round(max_score_diff, 6),
            "max_box_diff_px": round(max_box_diff, 3),
            "min_mask_iou": round(min_mask_iou, 6) if detections else None}


def gate_passed(equivalence):
    return (equivalence["counts_equal_per_image"] is GATE["counts_equal"]
            and equivalence["max_score_diff"] <= GATE["max_score_diff"]
            and (equivalence["min_mask_iou"] or 0) >= GATE["min_mask_iou"])


def band_analysis(serial_scores, batched_scores):
    """Query-level score drift near the keep threshold.

    Inputs are parallel lists of per-(image, concept) score lists (the 200
    query probs each, captured before thresholding), so pairing is exact
    per query — not by kept-detection order, which a flip would break.
    A flip is a query kept by one arm and dropped by the other; the band
    breakdown shows whether flips live where bf16 drift can reach.
    """
    diffs = []
    flips = flips_in_band = 0
    in_band = 0
    for serial, batched in zip(serial_scores, batched_scores):
        for a, b in zip(serial, batched):
            diffs.append(abs(a - b))
            if BAND[0] <= a <= BAND[1] or BAND[0] <= b <= BAND[1]:
                in_band += 1
            if (a > THRESHOLD) != (b > THRESHOLD):
                flips += 1
                if BAND[0] <= a <= BAND[1] and BAND[0] <= b <= BAND[1]:
                    flips_in_band += 1
    return {
        "queries_compared": len(diffs),
        "score_diff_mean": round(sum(diffs) / len(diffs), 6) if diffs else None,
        "score_diff_p95": round(percentile(diffs, 95), 6) if diffs else None,
        "score_diff_max": round(max(diffs), 6) if diffs else None,
        "queries_in_band_0.4_0.6": in_band,
        "threshold_flips": flips,
        "flips_with_both_scores_in_band": flips_in_band,
    }
