# Spyglass engine

Images or videos plus text concepts in, annotated dataset out (COCO, YOLO detection, YOLO segmentation).
Discovery (`discover_app.py`, Modal app `spyglass-discover`) captions sampled frames with SAMTok-v2,
extracts object spans with GLiNER (category preserved), and returns concepts; the API verifies
ambiguous ones with Clef-2. Its submit endpoint takes the same job payload as the runner.
Private: the engine and infrastructure are not meant to be published with the CLI.

## Run locally (no GPU, no cost)

Needs `ffmpeg`/`ffprobe` on PATH, about 8 GB of free RAM and access to
[facebook/sam3](https://huggingface.co/facebook/sam3) (`hf auth login`).

```bash
uv venv --python 3.12 .venv && source .venv/bin/activate
uv pip install -r requirements-dev.txt --extra-index-url https://download.pytorch.org/whl/cpu --index-strategy unsafe-best-match
uv pip install --no-deps git+https://github.com/facebookresearch/sam3@e5c4f025d249bee7882e25251e6c331f3830d101
python -m spyglass_engine ./images --objects "hand,screwdriver" --format yolo-seg --output ./out/dataset
pytest -q tests        # the model is faked; ffmpeg is used for video tests
```

The API's runner is `RUNNER_SECRET=... python -m spyglass_engine.runner`. `RUNNER_SECRET` must match the
API's, and `RUNNER_PORT` sets the port (default 8788).

## Run on Modal (costs money)

`modal_service.py` is the deployed runner (`modal deploy modal_service.py`). `modal_app.py` is a one-off
experiment script; see its docstring. Both select/extract frames before inference; the experiment script passes
that same selection to export after GPU inference so video probing and decoding are not repeated.
Guards: one GPU at most, none kept warm, 30 s idle window, 15 min timeout, no retries, 100 images per run.
Set a spending limit in the Modal dashboard before the first run.

## Licence of the model

SAM 3 code and weights are under the [SAM License](https://github.com/facebookresearch/sam3/blob/main/LICENSE)
(read 2026-12-12): royalty-free use including hosting, redistribution only under the same licence, no military,
weapons, nuclear, espionage or sanctioned uses; privacy law applies to what you process. It is not an OSI
licence and Meta may amend it. Get legal review, and pass the use restrictions into Spyglass's own terms,
before selling.

## Known limits

- Instances are annotated per frame; no tracking.
- YOLO segmentation keeps the largest outline of each instance; holes and detached parts are lost (counted in report.json).
- `--dedup` is a plain grey-level difference. It can drop a frame where only something small changed.
- On CPU the official code's hard-coded CUDA placements are redirected (see `model.py`); use it for checks, not production.
