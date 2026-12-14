"""Guarded torch.compile A/B on one L4 container. Costs money.

Run from engine/ on a machine with Modal auth:

    modal run bench_compile_modal.py --out ../benchmarks/results/YYYY-MM-DD-torch-compile-ab-<session>.json

Pick a unique <session> suffix per run: results are immutable history and
an existing --out file is refused before any GPU time is spent.

Why: the 2026-12-14 profile put 57% of inference in the image tower and 41%
in the grounding head (2 concepts); compile is the one optimisation that
attacks the tower; the head hard-fails under Dynamo (pin_memory in its geometry encoder). This measures, in one container and one model instance:
eager time, compile warmup cost (first compiled call per stage), compiled
time, and detection equivalence (count, score/box drift, mask IoU) on
variants of one COCO image with real detections. Small sample on purpose:
per-frame deltas extrapolate to a 500-frame job, declared as extrapolation.
Guards mirror modal_app.py: one GPU, none kept warm, 30 s idle, no retries.
"""

import json
import time
from datetime import date
from pathlib import Path

import modal

from modal_app import GPU, weights
from modal_app import image as _image

image = _image.add_local_python_source("modal_app", "bench_compile_modal")
app = modal.App("spyglass-compile-benchmark", image=image)

IMAGE_URL = "https://s3.amazonaws.com/images.cocodataset.org/val2017/000000039769.jpg"
CONCEPTS = ["cat", "remote", "couch"]


@app.cls(gpu=GPU, cpu=8, volumes={"/weights": weights},
         secrets=[modal.Secret.from_name("huggingface-secret")],
         min_containers=0, max_containers=1, scaledown_window=30, timeout=20 * 60, retries=0)
class Bench:
    @modal.enter()
    def load(self):
        from spyglass_engine.model import Sam3

        started = time.monotonic()
        self.model = Sam3()  # eager; compile wrappers are swapped in for the A/B
        self.load_seconds = round(time.monotonic() - started, 2)
        weights.commit()

    @modal.method()
    def run(self, variants=24):
        import io
        import urllib.request

        import torch
        from PIL import Image, ImageOps

        from spyglass_engine.model import GuardedCompile

        data = urllib.request.urlopen(IMAGE_URL, timeout=60).read()
        base = Image.open(io.BytesIO(data)).convert("RGB")
        images = []
        for i in range(variants):
            img = base
            if i % 2:
                img = ImageOps.mirror(img)
            if i % 3:
                w, h = img.size
                img = img.crop((0, 0, int(w * (0.8 + 0.05 * (i % 4))), h))
            images.append(img)

        def timed_round():
            torch.cuda.synchronize()
            started = time.monotonic()
            out = [self.model(img, CONCEPTS) for img in images]
            torch.cuda.synchronize()
            return round(time.monotonic() - started, 3), out

        timed_round()  # warmup, eager
        eager_seconds, eager = timed_round()
        eager_seconds2, _ = timed_round()

        # Tower only: the grounding head hard-fails under Dynamo (pin_memory
        # on a fake tensor in the geometry encoder, measured 2026-12-14).
        self.model._encode_image = GuardedCompile(torch, self.model._encode_image, "image_tower")
        wrappers = {"image_tower": self.model._encode_image}
        compile_seconds, _ = timed_round()  # first compiled calls pay compilation
        compiled_seconds, compiled = timed_round()
        compiled_seconds2, _ = timed_round()

        equivalence = compare(eager, compiled)
        per_frame_eager = min(eager_seconds, eager_seconds2) / variants
        per_frame_compiled = min(compiled_seconds, compiled_seconds2) / variants
        billed = self.load_seconds + eager_seconds + eager_seconds2 + compile_seconds \
            + compiled_seconds + compiled_seconds2 + 30  # scaledown; warmup/fetch excluded, declared
        return {
            "operation": "torch_compile_ab",
            "measured": date.today().isoformat(),
            "code": "perf/torch-compile-guarded (SPYGLASS_COMPILE, GuardedCompile fallback)",
            "environment": {"provider": "modal", "gpu": torch.cuda.get_device_name(), "cpu": 8,
                            "model": "SAM 3 (official, bf16)",
                            "peak_vram_bytes": torch.cuda.max_memory_allocated()},
            "workload": f"{variants} variants (mirror/crop) of COCO val2017 000000039769, "
                        f"{len(CONCEPTS)} concepts ({', '.join(CONCEPTS)}), same container/model, "
                        "eager rounds then compiled rounds",
            "metrics": {
                "load_seconds": self.load_seconds,
                "eager_round_seconds": [eager_seconds, eager_seconds2],
                "compile_warmup_round_seconds": compile_seconds,
                "compiled_round_seconds": [compiled_seconds, compiled_seconds2],
                "seconds_per_frame_eager": round(per_frame_eager, 4),
                "seconds_per_frame_compiled": round(per_frame_compiled, 4),
                "compile_status": {name: w.status() for name, w in wrappers.items()},
                "equivalence": equivalence,
                "extrapolation_500_frames_2_concepts": (
                    "per-frame delta at 3 concepts scaled by inference share; "
                    "compile warmup amortises over the job — see report, not a measurement"),
                "billed_seconds_estimate": round(billed, 1),
                "cost_usd_estimate": round(billed * (0.000206 + 8 * 0.0000131), 3),
                "cost_basis": "Modal list prices Dec 2026; excludes eager warmup round and image "
                              "fetch (seconds), memory not included; estimate, not an invoice",
            },
            "caveats": "One source image and its variants: equivalence and per-frame timing on "
                       "real detections, not a production workload. Compiled numerics may drift "
                       "in last bits; equivalence is detection count + score/box drift + mask IoU, "
                       "not bit equality.",
        }


def compare(eager, compiled):
    """Detection-level equivalence between eager and compiled outputs."""
    import numpy as np

    counts_equal = all(len(a) == len(b) for a, b in zip(eager, compiled))
    max_score_diff = max_box_diff = 0.0
    min_mask_iou = 1.0
    detections = 0
    for a_list, b_list in zip(eager, compiled):
        for a, b in zip(a_list, b_list):
            detections += 1
            max_score_diff = max(max_score_diff, abs(a["score"] - b["score"]))
            max_box_diff = max(max_box_diff,
                               max(abs(x - y) for x, y in zip(a["box"], b["box"])))
            inter = np.logical_and(a["mask"], b["mask"]).sum()
            union = np.logical_or(a["mask"], b["mask"]).sum()
            if union:
                min_mask_iou = min(min_mask_iou, float(inter / union))
    return {"detections_eager": sum(len(a) for a in eager),
            "detections_compiled": sum(len(b) for b in compiled),
            "counts_equal_per_image": counts_equal,
            "max_score_diff": round(max_score_diff, 6),
            "max_box_diff_px": round(max_box_diff, 3),
            "min_mask_iou": round(min_mask_iou, 6) if detections else None}


@app.local_entrypoint()
def main(out: str = "", variants: int = 24):
    if not out:
        raise SystemExit("--out is required: results land in benchmarks/results/, never just stdout")
    target = Path(out)
    if target.exists():
        raise SystemExit(f"result already exists: {target}; choose a new --out path")
    record = Bench().run.remote(variants)
    try:
        with target.open("x", encoding="utf-8") as output:
            output.write(json.dumps(record, indent=2) + "\n")
    except FileExistsError:
        print(json.dumps(record, indent=2), flush=True)
        raise SystemExit(
            f"{target} appeared during the run; refusing to overwrite it — "
            "the record was printed to stdout, save it under a unique name")
    print(json.dumps(record, indent=2))
