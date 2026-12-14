"""The concept-batch A/B analysis, validated locally: percentiles, cost,
equivalence gate and threshold-band drift on synthetic inputs."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bench_concept_batch_analysis import (band_analysis, compare_detections,
                                          cost_per_1000_frames, gate_passed,
                                          percentile, summarize_latencies)


def test_percentile_and_summary_declare_sample():
    assert percentile([10, 20, 30, 40], 50) == 25
    assert percentile([], 95) is None
    summary = summarize_latencies([100.0] * 57 + [200.0, 300.0, 400.0])
    assert summary["sample_frames"] == 60
    assert summary["p50_ms"] == 100.0
    assert summary["p95_ms"] > 100.0  # top frames, labelled by sample size
    assert summary["max_ms"] == 400.0


def test_cost_per_1000_uses_recorded_rates():
    cost = cost_per_1000_frames(743.0, fixed_seconds=57.0)
    assert cost["inference_seconds_per_1000"] == 743.0
    assert cost["cost_usd_per_1000_estimate"] == round(
        743 * (0.000206 + 8 * 0.0000131), 4)
    assert cost["with_fixed_cost"]["cost_usd_per_1000_estimate"] == round(
        800 * (0.000206 + 8 * 0.0000131), 4)
    assert "estimate not invoice" in cost["cost_basis"]


def _detection(score, mask):
    return {"class_id": 0, "score": score, "box": [0.0, 0.0, 10.0, 10.0],
            "mask": mask}


def test_compare_and_gate():
    mask = np.ones((4, 4), dtype=bool)
    serial = [[_detection(0.9, mask)], []]
    same = [[_detection(0.905, mask)], []]
    equivalence = compare_detections(serial, same)
    assert equivalence["counts_equal_per_image"] is True
    assert equivalence["min_mask_iou"] == 1.0
    assert gate_passed(equivalence) is True
    flipped = [[_detection(0.9, mask), _detection(0.51, mask)], []]
    assert gate_passed(compare_detections(serial, flipped)) is False


def test_band_analysis_counts_flips_and_drift():
    serial = [[0.49, 0.51, 0.9, 0.1]]
    batched = [[0.51, 0.49, 0.905, 0.1]]
    band = band_analysis(serial, batched)
    assert band["queries_compared"] == 4
    assert band["threshold_flips"] == 2
    assert band["flips_with_both_scores_in_band"] == 2
    assert band["queries_in_band_0.4_0.6"] == 2
    assert band["score_diff_max"] == 0.02


def test_match_detections_survives_a_flip():
    # Round 1 paired in output order: one extra batched detection shifted
    # every later pair. Class+IoU matching must pair the real matches and
    # report the flip as unmatched instead.
    from bench_concept_batch_analysis import gate2_passed, match_detections

    mask_a = np.zeros((4, 4), dtype=bool)
    mask_a[:2] = True
    mask_b = np.zeros((4, 4), dtype=bool)
    mask_b[2:] = True
    serial = [[_detection(0.9, mask_a), _detection(0.8, mask_b)]]
    batched = [[_detection(0.9, mask_a), _detection(0.51, mask_a),
                _detection(0.8, mask_b)]]
    matched = match_detections(serial, batched)
    assert matched["matched_pairs"] == 2
    assert matched["unmatched_batched"] == 1
    assert matched["unmatched_serial"] == 0
    assert matched["matched_min_mask_iou"] == 1.0
    band = {"threshold_flips": 1, "queries_compared": 200}
    # 1 flip / 200 queries = 50 per 10k: gate2 must fail on flips alone.
    assert gate2_passed(matched, band)["passed"] is False
    clean_band = {"threshold_flips": 4, "queries_compared": 24000}
    clean = match_detections(serial, serial)
    assert clean["unmatched_rate_vs_serial"] == 0.0
    assert gate2_passed(clean, clean_band)["passed"] is True


def test_selective_verdict_criterion_declared():
    from bench_concept_batch_analysis import selective_verdict

    batched = {"score_diff_max": 0.49, "threshold_flips": 4}
    resolved = selective_verdict(
        batched, {"score_diff_max": 0.008, "threshold_flips": 0})
    assert resolved["verdict"] == "resolves"
    # A flip alone blocks "resolves" even with a tiny max diff.
    flipped = selective_verdict(
        batched, {"score_diff_max": 0.008, "threshold_flips": 1})
    assert flipped["verdict"] == "partial"
    partial = selective_verdict(
        batched, {"score_diff_max": 0.04, "threshold_flips": 2})
    assert partial["verdict"] == "partial"
    assert partial["shrink_factor"] == 12.25
    no = selective_verdict(
        batched, {"score_diff_max": 0.30, "threshold_flips": 4})
    assert no["verdict"] == "no"
