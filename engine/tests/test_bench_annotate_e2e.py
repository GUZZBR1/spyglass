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


def test_profile_counts_only_real_text_encodes():
    # Cache hits must not count as encodes: warmup encodes both concepts,
    # measured arms only look them up.
    from types import SimpleNamespace

    from bench_annotate_e2e import Profile

    class Backbone:
        def __init__(self):
            self.encodes = 0

        def forward_text(self, concepts, device=None):
            self.encodes += 1
            return {"concept": concepts[0]}

    backbone = Backbone()

    class Model:
        torch = None
        processor = SimpleNamespace(model=SimpleNamespace(backbone=backbone))

        def __init__(self):
            self.cache = {}

        def _encode_image(self, pixels):
            return pixels

        def _forward_grounding(self, **kwargs):
            return {}

        def _language_outputs(self, concept):
            if concept not in self.cache:
                self.cache[concept] = backbone.forward_text([concept])
            return self.cache[concept]

    model = Model()
    with Profile(model) as profile:
        assert profile.profiled is True
        for concept in ("hand", "screwdriver"):  # warmup: cache misses
            model._language_outputs(concept)
        warmup = profile.snapshot()
        for _ in range(500):  # measured arm: cache hits only
            for concept in ("hand", "screwdriver"):
                model._language_outputs(concept)
        arm = profile.snapshot()
    assert warmup["text_encode_calls"] == 2
    assert arm["text_encode_calls"] == 0
    assert backbone.encodes == 2
    # Originals restored on exit.
    assert model.processor.model.backbone.forward_text.__self__ is backbone


def test_write_record_exclusive_refuses_overwrite(tmp_path):
    import pytest

    from bench_annotate_e2e import write_record_exclusive

    out = tmp_path / "2026-12-14-annotate-e2e-prefetch-ab.json"
    write_record_exclusive(out, {"session": 1})
    with pytest.raises(FileExistsError):
        write_record_exclusive(out, {"session": 2})
    assert '"session": 1' in out.read_text()


def test_result_record_bills_warmup_execution_time():
    from bench_annotate_e2e import result_record

    ab = {"selection_seconds": 3.0, "warmup_seconds": 12.0,
          "execution_seconds": 100.0,
          "runs": [{"seconds_total": 40.0}, {"seconds_total": 40.0}],
          "annotations_equal": True, "annotations_per_run": [0, 0]}
    record = result_record(ab, date="2026-12-14", code="test",
                           environment={}, workload="test",
                           load_seconds=10.0, generation_seconds=5.0)
    metrics = record["metrics"]
    # load 10 + generation 5 + execution 100 (incl. 12 s warmup) + 30 scaledown,
    # not load + generation + selection + arm totals + scaledown.
    assert metrics["billed_seconds_estimate"] == 145.0
    assert metrics["warmup_seconds"] == 12.0
    assert metrics["execution_seconds"] == 105.0
