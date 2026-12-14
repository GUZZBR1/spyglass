"""Real end-to-end A/B + profile on one L4 container. Costs money.

Run from engine/ on a machine with Modal auth:

    modal run bench_annotate_e2e_modal.py --frames 500 --concepts "hand,screwdriver" \
        --out ../benchmarks/results/YYYY-MM-DD-annotate-e2e-prefetch-ab-<session>.json

Pick a unique <session> suffix per run: results are immutable history and
an existing --out file is refused before any GPU time is spent.

One container session: model load, synthetic video generation, one frame
selection, then annotate arms SPYGLASS_PREFETCH=0 -> default -> 0 on the same
frames (see bench_annotate_e2e.py). Expected billed time is load (~25 s) +
generation/selection (~1 min) + three ~3 min arms + 30 s scaledown, roughly
US$ 0.20 at Dec 2026 list prices. Guards mirror modal_app.py: one GPU, none
kept warm, 30 s idle window, no retries.
"""

import json
import time
from datetime import date
from pathlib import Path

import modal

from modal_app import GPU, weights
from modal_app import image as _image

image = _image.add_local_python_source("modal_app", "bench_annotate_e2e", "bench_annotate_e2e_modal")
app = modal.App("spyglass-annotate-e2e-benchmark", image=image)


@app.cls(gpu=GPU, cpu=8, volumes={"/weights": weights},
         secrets=[modal.Secret.from_name("huggingface-secret")],
         min_containers=0, max_containers=1, scaledown_window=30, timeout=30 * 60, retries=0)
class Bench:
    @modal.enter()
    def load(self):
        from spyglass_engine.model import Sam3

        started = time.monotonic()
        self.model = Sam3()
        self.load_seconds = round(time.monotonic() - started, 2)
        weights.commit()

    @modal.method()
    def run(self, frames, concepts):
        import tempfile

        import torch

        from bench_annotate_e2e import make_synthetic_video, result_record, run_ab

        execution_started = time.monotonic()
        with tempfile.TemporaryDirectory(prefix="spyglass-e2e-") as tmp:
            video = Path(tmp) / "synthetic.mp4"
            generation = make_synthetic_video(video)
            torch.cuda.reset_peak_memory_stats()
            ab = run_ab(self.model, video, concepts, frames=frames, workdir=Path(tmp) / "runs")
            execution_seconds = time.monotonic() - execution_started
            record = result_record(
                ab,
                date=date.today().isoformat(),
                code="PR #32 branch arena/8f674697-spyglass (7da65ee) + bench/annotate-e2e-profile",
                environment={"provider": "modal", "gpu": torch.cuda.get_device_name(), "cpu": 8,
                             "model": "SAM 3 (official, bf16)",
                             "peak_vram_bytes": torch.cuda.max_memory_allocated()},
                workload=(f"{frames} frames sampled from synthetic 60 s 720p30 testsrc2 video, "
                          f"{len(concepts)} concepts ({', '.join(concepts)}), "
                          "arms SPYGLASS_PREFETCH=0/default/0, same selected frames"),
                load_seconds=self.load_seconds,
                generation_seconds=generation,
                execution_seconds=execution_seconds)
        return record


@app.local_entrypoint()
def main(frames: int = 500, concepts: str = "hand,screwdriver", out: str = ""):
    if not out:
        raise SystemExit("--out is required: results land in benchmarks/results/, never just stdout")
    if Path(out).exists():
        raise SystemExit(
            f"{out} already exists: benchmark results are immutable history, "
            "one file per session — pick a unique --out name before spending GPU time")
    record = Bench().run.remote(frames, [c.strip() for c in concepts.split(",") if c.strip()])
    from bench_annotate_e2e import write_record_exclusive
    try:
        write_record_exclusive(out, record)
    except FileExistsError:
        print(json.dumps(record, indent=2), flush=True)
        raise SystemExit(
            f"{out} appeared during the run; refusing to overwrite it — "
            "the record was printed to stdout, save it under a unique name")
    print(json.dumps(record, indent=2))
