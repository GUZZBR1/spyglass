"""The e2e harness, smoked with the fake model: same frames, both arms, diff."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bench_annotate_e2e import FakePredictor, cost_estimate, make_synthetic_video, run_ab


def test_ab_arms_agree_on_annotations(tmp_path):
    video = tmp_path / "synthetic.mp4"
    make_synthetic_video(video, seconds=6, rate=10, size="320x240")
    ab = run_ab(FakePredictor(), video, ["hand", "screwdriver"], frames=12,
                workdir=tmp_path / "runs", warmup_frames=4)
    assert ab["frames"] == 12
    assert [r["prefetch_setting"] for r in ab["runs"]] == ["0", "default", "0"]
    assert ab["runs"][0]["prefetch_depth"] == 0
    assert ab["runs"][1]["prefetch_depth"] > 1
    assert all(r["images"] == 12 and r["objects"] == 24 for r in ab["runs"])
    assert ab["annotations_equal"] is True
    assert ab["annotations_per_run"] == [24, 24, 24]
    # The fake has no tower/head to wrap: profile must say so, not invent zeros.
    assert all(r["stages"]["profiled"] is False for r in ab["runs"])


def test_cost_estimate_uses_recorded_rates():
    estimate = cost_estimate(1000)
    assert estimate["billed_seconds_estimate"] == 1000
    assert estimate["cost_usd_estimate"] == round(1000 * (0.000206 + 8 * 0.0000131), 3)
