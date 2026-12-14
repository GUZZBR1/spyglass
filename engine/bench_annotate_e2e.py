"""End-to-end annotate A/B + tower/head profile, in one container session.

Answers the two numbers PR #32 left open:
  1. Honest end-to-end job time for a 500-frame / 2-concept job with
     SPYGLASS_PREFETCH=0 vs the default, on the same selected frames, with an
     annotation diff. Sequence is 0 -> default -> 0 (sandwich) after a short
     warmup, so order effects show up instead of hiding in the delta.
  2. Where a frame's inference time goes: image tower (forward_image) vs
     grounding head (forward_grounding, once per concept) vs the rest
     (transform, text cache, post-processing). This decides whether
     torch.compile, frame batching, or one-forward-for-all-concepts is the
     next optimisation worth its risk.

The workload is a synthetic 720p30 video generated inside the container
(testsrc2), sampled to --frames frames. It is NOT the 600 s video behind the
recorded 178 s job, so totals are comparable across the A/B arms, not against
that number; selection/extraction time is reported separately for the same
reason.

Local smoke (no GPU, no cost, fake model):
    python bench_annotate_e2e.py --fake --frames 12 --out /tmp/e2e-smoke.json

Real run (costs money, L4): see bench_annotate_e2e_modal.py.
"""

import argparse
import contextlib
import json
import os
import subprocess
import tempfile
import time
from pathlib import Path

# Modal list prices, Dec 2026 (rate card read 2026-12-12; see benchmarks/latest.json).
L4_USD_PER_SECOND = 0.000206
CPU_USD_PER_CORE_SECOND = 0.0000131
CONTAINER_CPUS = 8
SCALEDOWN_SECONDS = 30


def make_synthetic_video(path, seconds=60, rate=30, size="1280x720"):
    """Deterministic moving-pattern video; ultrafast so generation stays cheap."""
    started = time.monotonic()
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi",
         "-i", f"testsrc2=size={size}:rate={rate}:duration={seconds}",
         "-c:v", "libx264", "-preset", "ultrafast", "-crf", "28", "-pix_fmt", "yuv420p",
         str(path)],
        check=True)
    return round(time.monotonic() - started, 2)


class Profile:
    """Accumulated seconds in the image tower, grounding head, and text encode.

    Wraps the bound methods Sam3 already isolates (model.py binds
    _encode_image/_forward_grounding once). Text encode wraps the backbone's
    forward_text, which Sam3 only calls on a cache miss — wrapping the cache
    lookup itself would count every hit as an encode. On CUDA it records
    events and only synchronises when read, so the wrapper does not
    serialise the pipeline it is measuring. A predictor without those
    methods (the fake) profiles as zeros with profiled=False.
    """

    def __init__(self, model):
        self.model = model
        backbone = getattr(getattr(getattr(model, "processor", None),
                                   "model", None), "backbone", None)
        self._targets = [(model, "_encode_image", "image_tower"),
                         (model, "_forward_grounding", "grounding_head"),
                         (backbone, "forward_text", "text_encode")]
        self.profiled = all(obj is not None and hasattr(obj, attr)
                            for obj, attr, _ in self._targets)
        self._events = {"image_tower": [], "grounding_head": [], "text_encode": []}
        self._wall = dict.fromkeys(self._events, 0.0)
        self._calls = dict.fromkeys(self._events, 0)
        self._originals = []
        self._torch = getattr(model, "torch", None)
        self._cuda = bool(self._torch is not None and self._torch.cuda.is_available())

    def __enter__(self):
        if not self.profiled:
            return self
        for obj, attr, key in self._targets:
            original = getattr(obj, attr)
            self._originals.append((obj, attr, original))
            setattr(obj, attr, self._wrap(original, key))
        return self

    def __exit__(self, *exc):
        for obj, attr, original in self._originals:
            setattr(obj, attr, original)
        self._originals.clear()
        return False

    def _wrap(self, original, key):
        def timed(*args, **kwargs):
            if self._cuda:
                start = self._torch.cuda.Event(enable_timing=True)
                end = self._torch.cuda.Event(enable_timing=True)
                start.record()
                try:
                    return original(*args, **kwargs)
                finally:
                    end.record()
                    self._events[key].append((start, end))
            before = time.perf_counter()
            try:
                return original(*args, **kwargs)
            finally:
                self._wall[key] += time.perf_counter() - before
                self._calls[key] += 1
        return timed

    def snapshot(self):
        """Seconds per stage since the last snapshot; resets the accumulators."""
        out = {}
        if self._cuda:
            self._torch.cuda.synchronize()
            for key, pairs in self._events.items():
                out[key] = round(sum(s.elapsed_time(e) for s, e in pairs) / 1000.0, 3)
                out[key + "_calls"] = len(pairs)
                pairs.clear()
        else:
            for key, seconds in self._wall.items():
                out[key] = round(seconds, 3)
                out[key + "_calls"] = self._calls[key]
                self._wall[key] = 0.0
                self._calls[key] = 0
        out["profiled"] = self.profiled
        return out


def _selection_tuple(selected, failures, duplicates):
    # annotate() closes the selection's workdir; hand it a no-op context so the
    # same extracted frames serve every arm, and keep the real workdir alive
    # in the caller.
    return (list(selected), list(failures), duplicates, contextlib.nullcontext())


def run_ab(predict, video, concepts, frames=500, workdir=None, sequence=("0", "default", "0"),
           warmup_frames=16):
    """Select once, then annotate the same frames under each prefetch setting."""
    from spyglass_engine import frames as frames_module
    from spyglass_engine.pipeline import annotate, prefetch_depth

    workdir = Path(workdir or tempfile.mkdtemp(prefix="spyglass-e2e-"))
    workdir.mkdir(parents=True, exist_ok=True)

    started = time.monotonic()
    selected, failures, duplicates, selection_workdir = frames_module.select([video], frames)
    selection_seconds = round(time.monotonic() - started, 2)
    if len(selected) < frames:
        raise RuntimeError(f"only {len(selected)} frames selected, wanted {frames}: {failures}")

    runs = []
    annotations = []
    warmup_seconds = 0.0
    with selection_workdir, Profile(predict) as profile:
        if warmup_frames:
            warmup_started = time.monotonic()
            annotate([video], concepts, workdir / "warmup", predict, "coco",
                     max_frames=warmup_frames,
                     selection=_selection_tuple(selected[:warmup_frames], [], 0))
            warmup_seconds = round(time.monotonic() - warmup_started, 2)
            profile.snapshot()  # warmup is billed, but not part of any arm
        for index, setting in enumerate(sequence):
            if setting == "default":
                os.environ.pop("SPYGLASS_PREFETCH", None)
            else:
                os.environ["SPYGLASS_PREFETCH"] = setting
            out = workdir / f"run{index}-prefetch-{setting}"
            report = annotate([video], concepts, out, predict, "coco", max_frames=frames,
                              selection=_selection_tuple(selected, failures, duplicates))
            stages = profile.snapshot()
            inference = report["seconds_inference"]
            stages["other_inference"] = round(
                inference - stages["image_tower"] - stages["grounding_head"]
                - stages["text_encode"], 3)
            runs.append({
                "prefetch_setting": setting,
                "prefetch_depth": prefetch_depth(),
                "seconds_total": report["seconds_total"],
                "seconds_inference": inference,
                "seconds_outside_inference": round(report["seconds_total"] - inference, 2),
                "images": report["images"],
                "objects": report["objects"],
                "objects_per_class": report["objects_per_class"],
                "failures": report["failures"],
                "stages": stages,
            })
            annotations.append(json.loads((out / "annotations.json").read_text()))
    os.environ.pop("SPYGLASS_PREFETCH", None)

    equal = all(other == annotations[0] for other in annotations[1:])
    return {
        "selection_seconds": selection_seconds,
        "warmup_seconds": warmup_seconds,
        # Whole in-container execution phase (selection + warmup + arms):
        # what the cost estimate bills, unlike the per-arm times.
        "execution_seconds": round(time.monotonic() - started, 2),
        "frames": len(selected),
        "concepts": concepts,
        "runs": runs,
        "annotations_equal": equal,
        "annotations_per_run": [len(a["annotations"]) for a in annotations],
    }


def cost_estimate(billed_seconds):
    rate = L4_USD_PER_SECOND + CONTAINER_CPUS * CPU_USD_PER_CORE_SECOND
    return {
        "billed_seconds_estimate": round(billed_seconds, 1),
        "cost_usd_estimate": round(billed_seconds * rate, 3),
        "cost_basis": (f"Modal list prices Dec 2026: L4 USD {L4_USD_PER_SECOND}/s plus "
                       f"{CONTAINER_CPUS} CPU cores at USD {CPU_USD_PER_CORE_SECOND}/core/s; "
                       "memory not included; estimate, not an invoice"),
    }


def result_record(ab, *, date, code, environment, workload, load_seconds,
                  generation_seconds, execution_seconds=None):
    # Bill the measured execution wall time (generation + selection +
    # warmup + arms), not just the arms: warmup runs on the same billed
    # container even though it is excluded from the A/B comparison.
    if execution_seconds is None:
        execution_seconds = (generation_seconds + ab.get("execution_seconds", 0))
    billed = load_seconds + execution_seconds + SCALEDOWN_SECONDS
    return {
        "operation": "annotate_e2e_prefetch_ab_and_profile",
        "measured": date,
        "code": code,
        "environment": environment,
        "workload": workload,
        "metrics": {
            "load_seconds": load_seconds,
            "video_generation_seconds": generation_seconds,
            "selection_seconds": ab["selection_seconds"],
            "warmup_seconds": ab.get("warmup_seconds"),
            "execution_seconds": round(execution_seconds, 2),
            "runs": ab["runs"],
            "annotations_equal": ab["annotations_equal"],
            "annotations_per_run": ab["annotations_per_run"],
            **cost_estimate(billed),
        },
        "caveats": ("Synthetic testsrc2 video generated in-container, not the 600 s video "
                    "behind the recorded 178 s job: arms are comparable to each other, "
                    "totals are not comparable to 178 s. Sandwich sequence 0/default/0 "
                    "after a 16-frame warmup. Stage times are CUDA-event sums around "
                    "forward_image / forward_grounding / forward_text (cached); "
                    "other_inference is the remainder (transform, post-processing)."),
    }


def write_record_exclusive(path, record):
    """Write a result record, refusing to overwrite an existing file.

    benchmarks/results/ is an immutable history, one file per session:
    reusing a dated filename must fail loudly, not replace the previous
    measurement. Returns the path written."""
    path = Path(path)
    with open(path, "x") as handle:
        handle.write(json.dumps(record, indent=2) + "\n")
    return path


class FakePredictor:
    """Deterministic stand-in for Sam3: same detections for the same frame size."""

    prepared_input = True
    info = {"model": "fake", "device": "cpu"}

    def __call__(self, image, concepts):
        import numpy as np

        width, height = image.width, image.height
        mask = np.zeros((height, width), bool)
        mask[10:30, 20:60] = True
        return [{"class_id": i, "score": 0.9, "box": [20.0, 10.0, 60.0, 30.0], "mask": mask}
                for i in range(len(concepts))]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fake", action="store_true", help="local smoke with a fake model")
    parser.add_argument("--frames", type=int, default=500)
    parser.add_argument("--concepts", default="hand,screwdriver")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    if not args.fake:
        raise SystemExit("real runs go through bench_annotate_e2e_modal.py (GPU, costs money)")

    with tempfile.TemporaryDirectory(prefix="spyglass-e2e-smoke-") as tmp:
        video = Path(tmp) / "synthetic.mp4"
        generation = make_synthetic_video(video, seconds=6, rate=10, size="320x240")
        ab = run_ab(FakePredictor(), video, args.concepts.split(","), frames=args.frames,
                    workdir=Path(tmp) / "runs", warmup_frames=min(4, args.frames))
    record = result_record(
        ab, date="smoke", code="local fake-model smoke, not a measurement",
        environment={"provider": "local", "gpu": None, "model": "fake"},
        workload=f"{args.frames} frames, {args.concepts}",
        load_seconds=0.0, generation_seconds=generation)
    Path(args.out).write_text(json.dumps(record, indent=2) + "\n")
    print(json.dumps(record, indent=2))


if __name__ == "__main__":
    main()
