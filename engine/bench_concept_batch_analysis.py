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
# Memory bills at the higher of requested/used (Modal list Dec 2026:
# US$ 0.00000222/GiB-second). The GT bench requests 8 GiB with a hard
# 16 GiB limit, so the worst-case session rate is bounded and a rigid
# dollar cap converts to a hard billed-seconds deadline.
MEMORY_USD_PER_GIB_SECOND = 0.00000222
MEMORY_REQUEST_GIB = 8
MEMORY_LIMIT_GIB = 16
WORST_RATE_USD_PER_SECOND = RATE_USD_PER_SECOND + \
    MEMORY_LIMIT_GIB * MEMORY_USD_PER_GIB_SECOND


def https_url(url):
    """COCO publishes http:// URLs and its HTTPS certificate does not
    match images.cocodataset.org; fetch the same objects from the S3
    bucket path over verified TLS, never in clear."""
    for prefix in ("http://images.cocodataset.org/",
                   "https://images.cocodataset.org/"):
        if url.startswith(prefix):
            return "https://s3.amazonaws.com/images.cocodataset.org/" + \
                url[len(prefix):]
    return "https://" + url[len("http://"):] if url.startswith("http://") else url


def cap_deadline_seconds(cap_usd, scaledown_seconds):
    """Seconds the remote call may run so load+compute+scaledown, billed
    at the worst-case rate, stays inside the rigid cap."""
    return cap_usd / WORST_RATE_USD_PER_SECOND - scaledown_seconds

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

# Ground-truth quality gate, declared before running (design in
# benchmarks/concept-batch-gt-gate.md; Lucas approved US$ 0.04 rigid cap
# 2026-12-14). Paired serial bf16 vs batched bf16 on the quality
# benchmark's 50 COCO val2017 images (seed 42, 342 GT instances) plus
# the 6 densest images reported separately. Margins are bounds on the
# paired difference (batched - serial). The round-2 equivalence gate
# failed and stays recorded as failed; this gate judges product
# quality against GT, it does not relax equivalence. 50 images is a
# preliminary filter, not proof of non-inferiority: 0.5 pp of recall
# is ~1.7 instances at this sample size.
GATE_GT = {"max_precision_drop_pp": 0.5, "max_recall_drop_pp": 0.5,
           "max_mean_iou_drop": 0.002, "max_review_minutes_increase_pct": 1.0,
           "max_dense_precision_drop_pp": 1.0,
           "max_dense_recall_drop_pp": 1.0, "rigid_cap_usd": 0.04,
           "match_iou_floor": 0.5}
# Independent 300-image validation (Lucas approved US$ 0.10 rigid cap
# 2026-12-14 after the preliminary gate passed every margin; design in
# benchmarks/concept-batch-gt-gate.md). Same margins, new seed, the
# preliminary 50 + dense 6 excluded. 300 images tightens the interval
# but does not guarantee it lands inside the margin.
GATE_GT_VALIDATION = {**GATE_GT, "rigid_cap_usd": 0.10}
# Review model recorded in the quality study: deleting a false positive
# ~5 s, adding a missed instance ~30 s. Same model both arms.
REVIEW_FP_SECONDS = 5.0
REVIEW_FN_SECONDS = 30.0


def score_image(gt, preds, iou_floor=None):
    """Greedy IoU>=floor matching of predictions against GT, one image.

    gt: [(category, bool mask)]; preds: [(category, bool mask, score)].
    Same methodology as benchmarks/quality.py: greedy by mask IoU within
    the same category. Returns sufficient statistics plus the match
    detail divergence examples are built from.
    """
    floor = GATE_GT["match_iou_floor"] if iou_floor is None else iou_floor
    candidates = []
    for gi, (gcat, gmask) in enumerate(gt):
        for pi, (pcat, pmask, _score) in enumerate(preds):
            if gcat != pcat:
                continue
            iou = _mask_iou(gmask, pmask)
            if iou >= floor:
                candidates.append((iou, gi, pi))
    used_g, used_p, matches = set(), set(), []
    for iou, gi, pi in sorted(candidates, reverse=True):
        if gi in used_g or pi in used_p:
            continue
        used_g.add(gi)
        used_p.add(pi)
        matches.append({"gt_index": gi, "pred_index": pi,
                        "category": gt[gi][0], "iou": iou,
                        "score": preds[pi][2]})
    return {
        "gt": len(gt), "pred": len(preds), "tp": len(matches),
        "fp": len(preds) - len(used_p), "fn": len(gt) - len(used_g),
        "iou_sum": sum(m["iou"] for m in matches),
        "matches": matches,
        "unmatched_gt": [gi for gi in range(len(gt)) if gi not in used_g],
        "unmatched_pred": [pi for pi in range(len(preds))
                           if pi not in used_p],
    }


def _arm_metrics(per_image):
    images = len(per_image)
    tp = sum(s["tp"] for s in per_image)
    fp = sum(s["fp"] for s in per_image)
    fn = sum(s["fn"] for s in per_image)
    gt = sum(s["gt"] for s in per_image)
    pred = sum(s["pred"] for s in per_image)
    iou_sum = sum(s["iou_sum"] for s in per_image)
    review_seconds = fp * REVIEW_FP_SECONDS + fn * REVIEW_FN_SECONDS
    return {
        "images": images, "gt_instances": gt, "predictions": pred,
        "tp": tp, "fp": fp, "fn": fn,
        # Full precision: margins and bootstrap consume these values;
        # rounding here once approved a 0.5057 pp precision drop as
        # exactly -0.500. Round only when presenting.
        "precision": tp / pred if pred else None,
        "recall": tp / gt if gt else None,
        "mean_iou_matched": iou_sum / tp if tp else None,
        "review_minutes_per_1000_images":
            review_seconds / images * 1000 / 60 if images else None,
    }


def _diff_metrics(serial, batched):
    def pp(a, b):
        return (b - a) * 100 if a is not None and b is not None else None
    review_delta_pct = 0.0 if not serial["review_minutes_per_1000_images"] \
        and not batched["review_minutes_per_1000_images"] else None
    if serial["review_minutes_per_1000_images"]:
        review_delta_pct = (
            batched["review_minutes_per_1000_images"]
            / serial["review_minutes_per_1000_images"] - 1) * 100
    return {
        "precision_delta_pp": pp(serial["precision"], batched["precision"]),
        "recall_delta_pp": pp(serial["recall"], batched["recall"]),
        "mean_iou_delta":
            batched["mean_iou_matched"] - serial["mean_iou_matched"]
        if serial["mean_iou_matched"] is not None
        and batched["mean_iou_matched"] is not None else None,
        "review_minutes_delta_pct": review_delta_pct,
        "tp_delta": batched["tp"] - serial["tp"],
        "fp_delta": batched["fp"] - serial["fp"],
        "fn_delta": batched["fn"] - serial["fn"],
    }


def paired_bootstrap(serial_per_image, batched_per_image, rounds=10000,
                     seed=42):
    """Paired per-image bootstrap CI for the quality differences.

    Resamples images with replacement (same resample both arms, seed
    fixed) and recomputes precision/recall/IoU/review differences from
    per-image sufficient statistics. At 50 images the interval is the
    honest statement of resolution; the point diff alone overclaims.
    """
    import random

    rng = random.Random(seed)
    n = len(serial_per_image)
    samples = {"precision_delta_pp": [], "recall_delta_pp": [],
               "mean_iou_delta": [], "review_minutes_delta_pct": []}
    for _ in range(rounds):
        idx = [rng.randrange(n) for _ in range(n)]
        diff = _diff_metrics(
            _arm_metrics([serial_per_image[i] for i in idx]),
            _arm_metrics([batched_per_image[i] for i in idx]))
        for key in samples:
            if diff[key] is not None:
                samples[key].append(diff[key])
    return {key: {"ci95_low": percentile(values, 2.5) if values else None,
                  "ci95_high": percentile(values, 97.5) if values else None,
                  "bootstrap_rounds": len(values)}
            for key, values in samples.items()}


def divergence_examples(items, serial_per_image, batched_per_image,
                        gt_categories, pred_categories, cap=20):
    """Where the arms actually differ against GT, worst first.

    items: workload items (id, subset, concepts); gt_categories[i] is
    the category list aligned with score_image's gt order for image i;
    pred_categories[arm][i] likewise for predictions. Categories:
    recall lost/gained (GT matched by one arm only), FP added/removed,
    and matched-IoU shifts > 0.05 on the same GT instance.
    """
    examples = []
    for i, item in enumerate(items):
        serial, batched = serial_per_image[i], batched_per_image[i]
        s_matched = {m["gt_index"]: m for m in serial["matches"]}
        b_matched = {m["gt_index"]: m for m in batched["matches"]}
        for gi in sorted(set(s_matched) | set(b_matched)):
            base = {"image_id": item["id"], "subset": item["subset"],
                    "category": gt_categories[i][gi]}
            if gi in s_matched and gi not in b_matched:
                examples.append({**base, "kind": "recall_lost_by_batched",
                                 "serial_iou": s_matched[gi]["iou"],
                                 "serial_score": s_matched[gi]["score"]})
            elif gi in b_matched and gi not in s_matched:
                examples.append({**base, "kind": "recall_gained_by_batched",
                                 "batched_iou": b_matched[gi]["iou"],
                                 "batched_score": b_matched[gi]["score"]})
            elif abs(s_matched[gi]["iou"] - b_matched[gi]["iou"]) > 0.05:
                examples.append({**base, "kind": "matched_iou_shift",
                                 "serial_iou": s_matched[gi]["iou"],
                                 "batched_iou": b_matched[gi]["iou"]})
        # FP identity across arms is by category+IoU pairing of the
        # unmatched predictions; unpaired ones are the divergences.
        s_fp = [pi for pi in serial["unmatched_pred"]]
        b_fp = [pi for pi in batched["unmatched_pred"]]
        paired_b = set()
        for pi in s_fp:
            match = None
            for pj in b_fp:
                if pj in paired_b:
                    continue
                if pred_categories["serial"][i][pi][0] == \
                        pred_categories["batched"][i][pj][0] and \
                        _mask_iou(pred_categories["serial"][i][pi][1],
                                  pred_categories["batched"][i][pj][1]) >= 0.5:
                    match = pj
                    break
            if match is None:
                examples.append({
                    "image_id": item["id"], "subset": item["subset"],
                    "category": pred_categories["serial"][i][pi][0],
                    "kind": "fp_removed_by_batched",
                    "serial_score": pred_categories["serial"][i][pi][2]})
            else:
                paired_b.add(match)
        for pj in b_fp:
            if pj not in paired_b:
                examples.append({
                    "image_id": item["id"], "subset": item["subset"],
                    "category": pred_categories["batched"][i][pj][0],
                    "kind": "fp_added_by_batched",
                    "batched_score": pred_categories["batched"][i][pj][2]})
    order = {"recall_lost_by_batched": 0, "fp_added_by_batched": 1,
             "matched_iou_shift": 2, "recall_gained_by_batched": 3,
             "fp_removed_by_batched": 4}
    examples.sort(key=lambda e: (order[e["kind"]], e["image_id"]))
    return {"total_divergences": len(examples),
            "by_kind": {kind: sum(1 for e in examples if e["kind"] == kind)
                        for kind in order},
            "examples": examples[:cap]}


def gt_gate_verdict(serial, batched, dense_serial, dense_batched,
                    gate=None):
    """Verdict against the pre-declared margins, per margin."""
    gate = gate or GATE_GT
    diff = _diff_metrics(serial, batched)
    dense_diff = _diff_metrics(dense_serial, dense_batched)
    checks = {
        "precision": diff["precision_delta_pp"] is not None and
            diff["precision_delta_pp"] >= -gate["max_precision_drop_pp"],
        "recall": diff["recall_delta_pp"] is not None and
            diff["recall_delta_pp"] >= -gate["max_recall_drop_pp"],
        "mean_iou": diff["mean_iou_delta"] is not None and
            diff["mean_iou_delta"] >= -gate["max_mean_iou_drop"],
        "review_minutes": diff["review_minutes_delta_pct"] is not None and
            diff["review_minutes_delta_pct"]
            <= gate["max_review_minutes_increase_pct"],
        "dense_precision": dense_diff["precision_delta_pp"] is not None and
            dense_diff["precision_delta_pp"]
            >= -gate["max_dense_precision_drop_pp"],
        "dense_recall": dense_diff["recall_delta_pp"] is not None and
            dense_diff["recall_delta_pp"]
            >= -gate["max_dense_recall_drop_pp"],
    }
    return {"passed": all(checks.values()), "checks": checks,
            "diff_batched_minus_serial": diff,
            "dense_diff_batched_minus_serial": dense_diff,
            "margins_declared_before_running": gate}
