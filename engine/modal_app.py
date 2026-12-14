"""SAM 3 on Modal. Running this costs money: see README.md before using it.

    modal secret create huggingface-secret HF_TOKEN=...   # once; the account must have access to facebook/sam3
    modal run modal_app.py --input ./images --objects "hand" --output ./dataset --max-images 10

Nothing stays warm: no minimum containers, at most one GPU, short idle window, hard timeout.
"""

import io
import json
from pathlib import Path

import modal

SAM3_COMMIT = "e5c4f025d249bee7882e25251e6c331f3830d101"
GPU = "L4"
BATCH = 8
MAX_IMAGES = 100  # hard ceiling for this experiment script; raise it deliberately

image = (
    modal.Image.debian_slim(python_version="3.12")
    .apt_install("git", "ffmpeg", "libgl1", "libglib2.0-0")
    .pip_install_from_requirements(str(Path(__file__).with_name("requirements.txt")))
    .run_commands(f"pip install --no-deps git+https://github.com/facebookresearch/sam3@{SAM3_COMMIT}")
    .pip_install("fastapi[standard]==0.119.0")
    .env({"HF_HOME": "/weights"})
    .add_local_python_source("spyglass_engine", "modal_app")
)
weights = modal.Volume.from_name("spyglass-weights", create_if_missing=True)
app = modal.App("spyglass-engine", image=image)


@app.cls(gpu=GPU, cpu=8,  # frame extraction decodes on CPU while the GPU waits
         volumes={"/weights": weights}, secrets=[modal.Secret.from_name("huggingface-secret")],
         min_containers=0, max_containers=1, scaledown_window=30, timeout=15 * 60, retries=0)
class Engine:
    @modal.enter()
    def load(self):
        import time

        from spyglass_engine.model import Sam3

        started = time.monotonic()
        self.model = Sam3()
        self.load_seconds = round(time.monotonic() - started, 2)
        weights.commit()

    @modal.method()
    def predict(self, images, concepts):
        """images: encoded bytes. Masks travel as COCO RLE, which is small."""
        import time

        import torch
        from PIL import Image

        from spyglass_engine.export import rle

        results, started = [], time.monotonic()
        torch.cuda.reset_peak_memory_stats()
        for data in images:
            detections = self.model(Image.open(io.BytesIO(data)).convert("RGB"), concepts)
            results.append([{**d, "mask": rle(d["mask"])} for d in detections])
        return {"results": results, "info": self.model.info, "load_seconds": self.load_seconds,
                "seconds": time.monotonic() - started, "peak_vram_bytes": torch.cuda.max_memory_allocated(),
                "gpu": torch.cuda.get_device_name()}


@app.local_entrypoint()
def main(input: str, objects: str, output: str, format: str = "coco", max_images: int = 10):
    """Frames are selected and exported on this machine; only inference runs on the GPU."""
    import time

    from spyglass_engine import frames
    from spyglass_engine.pipeline import annotate, clean_concepts

    if not 0 < max_images <= MAX_IMAGES:
        raise SystemExit(f"--max-images must be between 1 and {MAX_IMAGES}")
    if format not in ("coco", "yolo", "yolo-seg"):
        raise SystemExit("--format must be coco, yolo or yolo-seg")
    concepts = clean_concepts(objects.split(","))
    target = Path(output)
    if target.exists() and any(target.iterdir()):
        raise SystemExit(f"output directory is not empty: {target}")
    started = time.monotonic()
    selection = frames.select([input], max_images)
    try:
        predictor = Remote(Engine(), selection[0], concepts)
        report = annotate([input], concepts, output, predictor, format, max_frames=max_images, selection=selection)
    finally:
        selection[3].cleanup()
    report["seconds_total_with_remote"] = round(time.monotonic() - started, 2)
    print(json.dumps(report, indent=2))


class Remote:
    """Sends the selected frames to the GPU in batches, then answers the pipeline from the results."""

    def __init__(self, engine, selected, concepts):
        from PIL import Image, ImageOps

        payloads = []
        for path, *_ in selected:
            buffer = io.BytesIO()
            with Image.open(path) as image:
                ImageOps.exif_transpose(image).convert("RGB").save(buffer, "PNG")
            payloads.append(buffer.getvalue())
        self.results, self.info = {}, {}
        for start in range(0, len(payloads), BATCH):
            batch = payloads[start:start + BATCH]
            reply = engine.predict.remote(batch, concepts)
            self.info = reply["info"]
            print(json.dumps({"batch": start // BATCH, "images": len(batch), "gpu": reply["gpu"],
                              "load_seconds": reply["load_seconds"], "inference_seconds": round(reply["seconds"], 2),
                              "peak_vram_bytes": reply["peak_vram_bytes"]}))
            for data, result in zip(batch, reply["results"], strict=True):
                self.results[_pixels(data)] = result

    def __call__(self, image, concepts):
        from pycocotools import mask as coco_mask

        buffer = io.BytesIO()
        image.save(buffer, "PNG")
        return [{**d, "mask": coco_mask.decode(d["mask"]).astype(bool)} for d in self.results[_pixels(buffer.getvalue())]]


def _pixels(data):
    import hashlib

    return hashlib.sha256(data).hexdigest()
