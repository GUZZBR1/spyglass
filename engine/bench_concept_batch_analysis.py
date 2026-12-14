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

# Round 2 gate, declared before running (2026-12-14, Lucas's three
# hypotheses). Round 1 paired detections in output order, so one threshold
# flip shifted every later pair in that image and manufactured IoU 0.0
# pairs; round 2 matches by class + mask IoU (greedy, IoU >= 0.5 to match)
# for final-output equivalence AND keeps exact per-query pairing for the
# internal divergence. Production-equivalence bar: at most 0.5% of serial
# detections unmatched, matched pairs keep min IoU >= 0.99 and max score
# diff <= 0.01, threshold flips <= 5 per 10k queries (0.05%). H2 (bf16
# instability) is confirmed clean only if the fp32 max per-query score
# diff on the dense subset is <= 0.01; a >= 10x shrink vs bf16 on the same
# subset without reaching 0.01 reads as numerics contributing, residual
# unexplained. No threshold moves after seeing results.
GATE2 = {"max_unmatched_rate": 0.005, "min_matched_mask_iou": 0.99,
         "max_matched_score_diff": 0.01, "max_flips_per_10k_queries": 5.0,
         "match_iou_floor": 0.5, "fp32_max_score_diff": 0.01,
         "fp32_shrink_factor": 10.0}
THRESHOLD = 0.5
BAND = (0.4, 0.6)  # scores near the keep threshold, where bf16 drift can flip

# Round 3 criterion, declared before running (2026-12-14, Lucas authorised
# US$ 0.03 with a rigid cap): selective fp32 dot-product scoring on the 6
# dense scenes at N=10. "Resolves" = selective-batched vs serial-bf16
# per-query max score diff <= 0.01 AND zero threshold flips on the dense
# subset; "partial" = max diff shrinks >= 10x vs batched-bf16 on the same
# subset without reaching the bar; anything else reads as the degradation
# already present before scoring (converting later cannot recover it).
# The round-2 equivalence gate stays failed and recorded as failed; this
# criterion judges the diagnostic, it does not retroactively pass gate2.
GATE3 = {"resolves_max_score_diff": 0.01, "resolves_max_flips": 0,
         "partial_shrink_factor": 10.0, "rigid_cap_usd": 0.03}


def selective_verdict(band_batched, band_selective):
    """Round-3 verdict from per-query band analyses vs serial bf16."""
    base = band_batched["score_diff_max"]
    selective = band_selective["score_diff_max"]
    shrink = round(base / selective, 2) if base and selective else None
    if (selective is not None
            and selective <= GATE3["resolves_max_score_diff"]
            and band_selective["threshold_flips"] <= GATE3["resolves_max_flips"]):
        verdict = "resolves"
    elif shrink is not None and shrink >= GATE3["partial_shrink_factor"]:
        verdict = "partial"
    else:
        verdict = "no"
    return {"verdict": verdict, "max_diff_batched_bf16": base,
            "max_diff_selective_fp32": selective, "shrink_factor": shrink,
            "flips_selective_fp32": band_selective["threshold_flips"],
            "criterion_declared_before_running": GATE3}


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


def _mask_iou(a, b):
    import numpy as np

    union = np.logical_or(a, b).sum()
    if not union:
        return 1.0
    return float(np.logical_and(a, b).sum() / union)


def match_detections(serial, batched, iou_floor=None):
    """Final-output equivalence: greedy class+IoU matching per image.

    Round 1 paired in output order; a single threshold flip shifted all
    later pairs and produced fake IoU-0 pairs. Here pairs are chosen by
    mask IoU within the same class (greedy, highest IoU first, floor
    GATE2['match_iou_floor']); what cannot pair is reported as unmatched
    per arm instead of contaminating the matched statistics. This judges
    the delivered output only — internal per-query divergence is
    band_analysis's job, kept alongside on purpose.
    """
    floor = GATE2["match_iou_floor"] if iou_floor is None else iou_floor
    matched_ious, matched_score_diffs = [], []
    unmatched_serial = unmatched_batched = 0
    for a_list, b_list in zip(serial, batched):
        candidates = []
        for i, a in enumerate(a_list):
            for j, b in enumerate(b_list):
                if a["class_id"] != b["class_id"]:
                    continue
                iou = _mask_iou(a["mask"], b["mask"])
                if iou >= floor:
                    candidates.append((iou, i, j))
        used_a, used_b = set(), set()
        for iou, i, j in sorted(candidates, reverse=True):
            if i in used_a or j in used_b:
                continue
            used_a.add(i)
            used_b.add(j)
            matched_ious.append(iou)
            matched_score_diffs.append(abs(a_list[i]["score"] - b_list[j]["score"]))
        unmatched_serial += len(a_list) - len(used_a)
        unmatched_batched += len(b_list) - len(used_b)
    total_serial = sum(len(a) for a in serial)
    return {
        "detections_serial": total_serial,
        "detections_batched": sum(len(b) for b in batched),
        "matched_pairs": len(matched_ious),
        "unmatched_serial": unmatched_serial,
        "unmatched_batched": unmatched_batched,
        "unmatched_rate_vs_serial": round(
            (unmatched_serial + unmatched_batched) / total_serial, 6)
        if total_serial else None,
        "matched_min_mask_iou": round(min(matched_ious), 6) if matched_ious else None,
        "matched_mean_mask_iou": round(sum(matched_ious) / len(matched_ious), 6)
        if matched_ious else None,
        "matched_max_score_diff": round(max(matched_score_diffs), 6)
        if matched_score_diffs else None,
    }


def gate2_passed(matched, band):
    """Round-2 gate on one concept count: matched output + query flips."""
    flips_per_10k = (band["threshold_flips"] / band["queries_compared"] * 10000
                      if band["queries_compared"] else None)
    return {
        "flips_per_10k_queries": round(flips_per_10k, 3)
        if flips_per_10k is not None else None,
        "passed": bool(
            matched["unmatched_rate_vs_serial"] is not None
            and matched["unmatched_rate_vs_serial"] <= GATE2["max_unmatched_rate"]
            and (matched["matched_min_mask_iou"] or 0) >= GATE2["min_matched_mask_iou"]
            and (matched["matched_max_score_diff"] or 0) <= GATE2["max_matched_score_diff"]
            and flips_per_10k is not None
            and flips_per_10k <= GATE2["max_flips_per_10k_queries"]),
    }
