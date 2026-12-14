"""Concept-batching A/B on one L4 container. Costs money; not yet run.

Run from engine/ on a machine with Modal auth:

    modal run bench_concept_batch_modal.py --out ../benchmarks/results/YYYY-MM-DD-concept-batch-ab.json

Why: the 2026-12-14 profile put 57% of inference in the image tower
(163 ms/frame, fixed) and 41% in the grounding head (58 ms/concept, linear
in concepts). SPYGLASS_CONCEPT_BATCH=1 routes every concept through one
grounding pass (img_ids=zeros(N), text_ids=arange(N) — the official
training collator's layout) instead of one pass per concept. The head's
FLOPs per concept do not disappear; what is measured here is how much of
the 58 ms is launch/serialisation overhead the L4 can parallelise, at
N = 2/5/10 concepts, plus detection equivalence. No attention crosses
concepts in the head, so equivalence should hold to bf16 kernel noise —
declared gate before running: per N, detection counts equal, max score
diff <= 0.01, min mask IoU >= 0.99; threshold flips counted, not hidden.

Same container, same model instance, serial/batched toggled by attribute;
two timed rounds per arm after warmup, min taken. Variants of one COCO
image with real detections (the synthetic e2e video has none, which would
make equivalence trivial). Expected billed time: load ~27 s + ~2 min of
rounds + 30 s scaledown, roughly US$ 0.06 at Dec 2026 list prices — inside
the ~US$ 0.25 left in the post-#32 budget. Guards mirror modal_app.py:
one GPU, none kept warm, 30 s idle, no retries.
"""

import json
import time
from datetime import date
from pathlib import Path

import modal

from modal_app import GPU, weights
from modal_app import image as _image

image = _image.add_local_python_source("modal_app", "bench_concept_batch_modal")
app = modal.App("spyglass-concept-batch-benchmark", image=image)

IMAGE_URL = "https://s3.amazonaws.com/images.cocodataset.org/val2017/000000039769.jpg"
CONCEPTS = ["cat", "remote", "couch", "dog", "person",
            "chair", "table", "book", "bottle", "cup"]
COUNTS = (2, 5, 10)
GATE = {"counts_equal": True, "max_score_diff": 0.01, "min_mask_iou": 0.99}


@app.cls(gpu=GPU, cpu=8, volumes={"/weights": weights},
         secrets=[modal.Secret.from_name("huggingface-secret")],
         min_containers=0, max_containers=1, scaledown_window=30, timeout=20 * 60, retries=0)
class Bench:
    @modal.enter()
    def load(self):
        from spyglass_engine.model import Sam3

        started = time.monotonic()
        self.model = Sam3()  # serial by default; arms toggle concept_batch
        self.load_seconds = round(time.monotonic() - started, 2)
        weights.commit()

    @modal.method()
    def run(self, variants=24):
        import io
        import urllib.request

        import torch
        from PIL import Image, ImageOps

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

        def timed_round(concepts, chunk):
            self.model.concept_batch = chunk
            torch.cuda.synchronize()
            started = time.monotonic()
            out = [self.model(img, concepts) for img in images]
            torch.cuda.synchronize()
            return round(time.monotonic() - started, 3), out

        billed = self.load_seconds + 30  # scaledown; fetch/warmup excluded, declared
        per_count = {}
        for count in COUNTS:
            concepts = CONCEPTS[:count]
            timed_round(concepts, 1)  # warmup, also fills the text cache
            serial_rounds, batched_rounds = [], []
            serial = batched = None
            for _ in range(2):
                seconds, serial = timed_round(concepts, 1)
                serial_rounds.append(seconds)
                seconds, batched = timed_round(concepts, None)  # one pass, all concepts
                batched_rounds.append(seconds)
            billed += sum(serial_rounds) + sum(batched_rounds)
            serial_ms = min(serial_rounds) / variants * 1000
            batched_ms = min(batched_rounds) / variants * 1000
            equivalence = compare(serial, batched)
            per_count[str(count)] = {
                "concepts": concepts,
                "serial_round_seconds": serial_rounds,
                "batched_round_seconds": batched_rounds,
                "ms_per_frame_serial": round(serial_ms, 1),
                "ms_per_frame_batched": round(batched_ms, 1),
                "speedup": round(serial_ms / batched_ms, 3),
                "equivalence": equivalence,
                "gate_passed": gate_passed(equivalence),
            }
        return {
            "operation": "concept_batch_ab",
            "measured": date.today().isoformat(),
            "code": "perf/concept-batch (SPYGLASS_CONCEPT_BATCH, stacked on PR #36)",
            "environment": {"provider": "modal", "gpu": torch.cuda.get_device_name(), "cpu": 8,
                            "model": "SAM 3 (official, bf16)",
                            "peak_vram_bytes": torch.cuda.max_memory_allocated()},
            "workload": f"{variants} variants (mirror/crop) of COCO val2017 000000039769, "
                        f"concept counts {list(COUNTS)}, same container/model, "
                        "serial vs one grounding pass per frame, two rounds per arm",
            "metrics": {
                "load_seconds": self.load_seconds,
                "gate_declared_before_running": GATE,
                "per_concept_count": per_count,
                "billed_seconds_estimate": round(billed, 1),
                "cost_usd_estimate": round(billed * (0.000206 + 8 * 0.0000131), 3),
                "cost_basis": "Modal list prices Dec 2026; excludes warmup rounds and image "
                              "fetch (seconds), memory not included; estimate, not an invoice",
            },
            "caveats": "One source image and its variants: timing and equivalence on real "
                       "detections, not a production workload. Batched bf16 numerics may "
                       "drift in last bits; equivalence is detection count + score/box "
                       "drift + mask IoU against the pre-declared gate, not bit equality. "
                       "Per-frame deltas extrapolate to jobs only at the same concept count.",
        }


def compare(serial, batched):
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


@app.local_entrypoint()
def main(out: str = "", variants: int = 24):
    if not out:
        raise SystemExit("--out is required: results land in benchmarks/results/, never just stdout")
    record = Bench().run.remote(variants)
    Path(out).write_text(json.dumps(record, indent=2) + "\n")
    print(json.dumps(record, indent=2))
