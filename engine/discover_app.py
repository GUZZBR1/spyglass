"""Concept discovery on Modal: `modal deploy discover_app.py`.

Separate app from the SAM 3 runner on purpose: discovery is rare and slow
(~30 s/sampled frame on a T4), labeling is frequent and fast. Sharing a
container would pay the SAMTok load on every labeling job. Scale-to-zero,
nothing stays warm.

Smoke test (costs about a cent):
    modal run discover_app.py --url https://s3.amazonaws.com/images.cocodataset.org/val2017/000000039769.jpg
"""

import modal

image = (
    modal.Image.debian_slim(python_version="3.12")
    .apt_install("libgl1", "libglib2.0-0")
    .pip_install("torch==2.10.0", "torchvision==0.25.0", "transformers>=5.6",
                 "accelerate", "pillow", "numpy", "gliner2[local]")
    .env({"HF_HOME": "/weights"})
    .add_local_python_source("spyglass_engine")
)
weights = modal.Volume.from_name("spyglass-weights", create_if_missing=True)
app = modal.App("spyglass-discover", image=image)


@app.cls(gpu="T4", cpu=4, volumes={"/weights": weights},
         secrets=[modal.Secret.from_name("huggingface-secret")],
         min_containers=0, max_containers=10, scaledown_window=30,
         timeout=5 * 60, retries=0)
class Discover:
    @modal.enter()
    def load(self):
        from spyglass_engine.discover import Discoverer, SpanExtractor

        self.discoverer = Discoverer()
        self.extractor = SpanExtractor()
        weights.commit()

    @modal.method()
    def caption(self, image_bytes: bytes) -> dict:
        import io

        from PIL import Image

        from spyglass_engine.concepts import aggregate_span_discoveries

        image = Image.open(io.BytesIO(image_bytes)).convert("RGB")
        result = self.discoverer.caption(image)
        result["concepts"] = [
            {"name": c.name, "categories": c.categories,
             "example_phrases": c.example_phrases}
            for c in aggregate_span_discoveries([self.extractor.spans(result["phrases"])])
        ]
        return result


@app.local_entrypoint()
def main(url: str):
    import json
    import urllib.request

    result = Discover().caption.remote(urllib.request.urlopen(url).read())
    print(json.dumps(result, indent=2, ensure_ascii=False))
