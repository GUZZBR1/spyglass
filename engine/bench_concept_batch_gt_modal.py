"""Concept-batching GT quality gate: paired serial vs batched vs ground truth.

Run from engine/ on a machine with Modal auth:

    modal run bench_concept_batch_gt_modal.py \
        --workload ../benchmarks/concept-batch-gt-workload.json \
        --out /tmp/concept-batch-gt-raw.json

Then score locally (no GPU, no billing) with
bench_concept_batch_gt_score.py against instances_val2017.json.

Lucas approved US$ 0.04 with a RIGID cap (2026-12-14): at the recorded
rate US$ 0.0003108/s that is ~128 billed seconds total, load and 30 s
scaledown included. One L4 session, two arms. If load+fetch already
ate the budget the session aborts before the arms; a failure mid-run
is recorded, never re-run.

Why: rounds 1-3 proved the speedup (1.46x at 10 concepts) and failed
the equivalence gate narrowly; selective fp32 scoring did not resolve
the divergence, which predates scoring. Equivalence to serial SAM 3
is not equivalence of quality against the real object — this gate
(benchmarks/concept-batch-gt-gate.md, margins in
bench_concept_batch_analysis.GATE_GT, declared before running) judges
precision/recall/IoU/review-cost against GT. The equivalence gate
stays failed and recorded as failed.

Workload: the quality benchmark's 50 COCO val2017 images (seed 42,
342 GT instances, GT category prompts per image, max 10) plus the 6
densest val2017 images as a separate subset. Dense images present up
to 13 categories; prompts are capped at 10 (the API regime under
test), chosen by GT instance count, and only GT instances of prompted
categories are scored — declared in the workload file. The batched
arm is the adaptive strategy proposed for production: serial below 3
concepts (batching loses at 2, measured round 1), one batched pass
at 3+. Images under 3 prompts therefore show no divergence by
construction; the verdict is about the adaptive strategy as a whole.

Budget arithmetic (estimate, declared before running): load ~21 s +
parallel fetch of 56 jpgs ~5 s + warmup ~1 s + two arms. Serial
estimate from the measured profile (163 ms tower + 58 ms/concept
head + post): 56 images, 210 prompts total -> ~26 s; batched arm
estimated at serial cost (conservative, no gain assumed) -> ~26 s.
+ 30 s scaledown = ~109 billed seconds ~ US$ 0.034. The abort guard
uses the conservative planned compute, so a slow load/fetch aborts
before spending the arms.
"""

import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import modal

from bench_concept_batch_analysis import (
    GATE_GT, GATE_GT_VALIDATION, RATE_USD_PER_SECOND)
from modal_app import GPU, weights
from modal_app import image as _image

image = _image.add_local_python_source(
    "modal_app", "bench_concept_batch_analysis",
    "bench_concept_batch_gt_modal")
app = modal.App("spyglass-concept-batch-benchmark", image=image)

CAP_USD = GATE_GT["rigid_cap_usd"]  # default; --cap-usd overrides
SCALEDOWN_SECONDS = 30
ADAPTIVE_MIN_CONCEPTS = 3  # serial 1-2, batched >= 3 (rounds 1-2 curve)


def planned_compute_seconds(items):
    """Conservative: both arms at serial profile cost, plus warmup."""
    serial = sum(0.180 + 0.065 * len(item["concepts"]) for item in items)
    return round(2 * serial + 2.0, 1)


@app.cls(gpu=GPU, cpu=8, volumes={"/weights": weights},
         secrets=[modal.Secret.from_name("huggingface-secret")],
         min_containers=0, max_containers=1, scaledown_window=30,
         timeout=10 * 60, retries=0)
class Bench:
    @modal.enter()
    def load(self):
        from spyglass_engine.model import Sam3

        started = time.monotonic()
        self.model = Sam3()
        self.load_seconds = round(time.monotonic() - started, 2)
        weights.commit()

    @modal.method()
    def run(self, items, cap_usd=CAP_USD):
        import torch

        self.torch = torch
        started = time.monotonic()
        images = fetch_images(items)
        fetch_seconds = round(time.monotonic() - started, 2)
        fixed = self.load_seconds + fetch_seconds + SCALEDOWN_SECONDS
        planned = planned_compute_seconds(items)
        cap_seconds = cap_usd / RATE_USD_PER_SECOND
        gate = GATE_GT_VALIDATION if cap_usd > GATE_GT["rigid_cap_usd"] \
            else GATE_GT
        record = {
            "operation": "concept_batch_gt_quality_gate",
            "measured": date.today().isoformat(),
            "code": "perf/concept-batch (PR #38, stacked on PR #36); "
                    "SPYGLASS_CONCEPT_BATCH default off; bench-only arms, "
                    "production untouched",
            "environment": {"provider": "modal",
                            "gpu": torch.cuda.get_device_name(), "cpu": 8,
                            "model": "SAM 3 (official, bf16 autocast)"},
            "workload": f"{len(items)} COCO val2017 images from the "
                        "committed workload file; GT category prompts "
                        "capped at 10/image; arms serial bf16 vs adaptive "
                        "batched bf16 (serial <3 concepts, one batched "
                        "pass >=3); scored locally vs GT",
            "metrics": {
                "load_seconds": self.load_seconds,
                "fetch_seconds": fetch_seconds,
                "images": len(items),
                "prompts_total": sum(len(i["concepts"]) for i in items),
                "rigid_cap_usd": cap_usd,
                "rigid_cap_billed_seconds": round(cap_seconds, 1),
                "planned_compute_seconds_conservative": planned,
                "margins_declared_before_running": gate,
            },
            "caveats": "Equivalence gate2 stays failed and recorded as "
                       "failed; this GT gate does not relax it. Dense "
                       "prompts capped at 10 by GT instance count; only "
                       "prompted-category GT scored. A larger sample "
                       "tightens the interval but does not guarantee it "
                       "lands inside the margin.",
        }
        if fixed + planned > cap_seconds:
            record["metrics"]["aborted_before_arms"] = (
                f"load+fetch+scaledown {fixed:.1f} s + planned compute "
                f"{planned} s would exceed the rigid cap of "
                f"{cap_seconds:.1f} billed seconds (US$ {cap_usd})")
            record["metrics"]["billed_seconds_estimate"] = round(fixed, 1)
            record["metrics"]["cost_usd_estimate"] = round(
                fixed * RATE_USD_PER_SECOND, 4)
            record["arms"] = {}
            return record

        compute_started = time.monotonic()
        try:
            arms = self.run_arms(items, images)
        except Exception as error:  # failure is recorded, never re-run
            import traceback

            record["metrics"]["error"] = f"{type(error).__name__}: {error}"
            record["metrics"]["traceback_tail"] = traceback.format_exc()[-1500:]
            billed = fixed + (time.monotonic() - compute_started)
            record["metrics"]["billed_seconds_estimate"] = round(billed, 1)
            record["metrics"]["cost_usd_estimate"] = round(
                billed * RATE_USD_PER_SECOND, 4)
            record["metrics"]["within_rigid_cap"] = billed <= cap_seconds
            record["arms"] = {}
            return record
        compute_seconds = time.monotonic() - compute_started
        billed = fixed + compute_seconds
        record["metrics"].update({
            "compute_seconds": round(compute_seconds, 2),
            "billed_seconds_estimate": round(billed, 1),
            "cost_usd_estimate": round(billed * RATE_USD_PER_SECOND, 4),
            "cost_basis": "Modal list prices Dec 2026 (benchmarks/latest.json): "
                          f"{billed:.1f} billed seconds (load + fetch + compute "
                          "+ 30 s scaledown) x US$ "
                          f"{RATE_USD_PER_SECOND:.7f}/s; memory not included; "
                          "estimate, not an invoice",
            "within_rigid_cap": billed <= cap_seconds,
        })
        record["arms"] = arms
        return record

    def run_arms(self, items, images):
        from spyglass_engine.export import rle

        # Warmup both paths on the first image so kernel warmup does not
        # land in the serial arm's first latency.
        self.model.concept_batch = 1
        self.model(images[0], items[0]["concepts"])
        self.model.concept_batch = None
        self.model(images[0], items[0]["concepts"])

        arms = {}
        for name in ("serial", "batched_adaptive"):
            per_item = []
            for item, img in zip(items, images):
                concepts = item["concepts"]
                if name == "serial" or len(concepts) < ADAPTIVE_MIN_CONCEPTS:
                    self.model.concept_batch = 1
                else:
                    self.model.concept_batch = None
                self.torch.cuda.synchronize()
                started = time.monotonic()
                detections = self.model(img, concepts)
                self.torch.cuda.synchronize()
                per_item.append({
                    "id": item["id"], "subset": item["subset"],
                    "concepts": concepts,
                    "seconds": round(time.monotonic() - started, 3),
                    "detections": [{**d, "mask": rle(d["mask"])}
                                   for d in detections],
                })
            arms[name] = per_item
        return arms


def fetch_images(items):
    import io
    import urllib.request

    from PIL import Image

    def fetch(item):
        data = urllib.request.urlopen(item["url"], timeout=60).read()
        return Image.open(io.BytesIO(data)).convert("RGB")

    with ThreadPoolExecutor(max_workers=32) as pool:
        return list(pool.map(fetch, items))


@app.local_entrypoint()
def main(workload: str = "", out: str = "", cap_usd: float = CAP_USD):
    if not workload or not out:
        raise SystemExit("--workload and --out are required")
    items = json.loads(Path(workload).read_text())["items"]
    record = Bench().run.remote(items, cap_usd)
    Path(out).write_text(json.dumps(record) + "\n")
    summary = {key: record[key] for key in ("operation", "measured", "metrics")}
    summary["arms"] = {name: len(per_item)
                       for name, per_item in record["arms"].items()}
    print(json.dumps(summary, indent=2))
