"""Concept discovery: SAMTok-v2 names what is in a frame.

The model writes a dense grounded caption with each object phrase wrapped
in ``<p>...</p>`` followed by mask tokens. We keep only the phrases: the
mask count is unreliable (measured 101 masks for 8 phrases on one COCO
image, 2026-12-13) and masks are SAM 3's job anyway. Phrases go through
``concepts.aggregate_discoveries`` to become concept names.
"""

from __future__ import annotations

import re
import time

PROMPT = (
    "Describe this image in detail. For each object you mention, output its "
    "segmentation mask inline, right after the phrase that refers to it."
)
MODEL_ID = "MSALabPKU/SAMTok-v2-2B"
TOKENIZER_ID = "MSALabPKU/SAMTok-v2-Tokenizer"
_PHRASE_RE = re.compile(r"<p>(.*?)</p>", re.DOTALL)


def parse_phrases(answer: str) -> list[str]:
    """Object phrases from a dense grounded caption, in order."""
    phrases = []
    for raw in _PHRASE_RE.findall(answer):
        phrase = " ".join(re.sub(r"<[^>]*>", "", raw).split()).strip(" ,.")
        if phrase:
            phrases.append(phrase)
    return phrases


class Discoverer:
    """SAMTok-v2-2B loaded once; caption one frame at a time.

    Measured on a Modal T4 (2026-12-13): ~30 s/frame warm for a 512-token
    caption, 8.19 GB VRAM peak. Discovery runs on sampled frames only
    (about one per minute of video), never on every labeled frame.
    """

    def __init__(self) -> None:
        import torch
        from transformers import AutoModelForImageTextToText, AutoProcessor

        self._torch = torch
        self.model = AutoModelForImageTextToText.from_pretrained(
            MODEL_ID, dtype=torch.bfloat16, device_map="auto").eval()
        self.processor = AutoProcessor.from_pretrained(MODEL_ID)

    def caption(self, image) -> dict:
        # Cap the frame before the processor: visual tokens scale with
        # pixels, and a full-resolution frame OOMs the T4 (measured
        # 13.6/14.6 GiB in production) where the 8.19 GB peak above was
        # measured on smaller frames. Concepts do not need full res.
        if max(image.size) > 1024:
            image = image.copy()
            image.thumbnail((1024, 1024))
        messages = [{"role": "user", "content": [
            {"type": "image", "image": image},
            {"type": "text", "text": PROMPT},
        ]}]
        inputs = self.processor.apply_chat_template(
            messages, add_generation_prompt=True, tokenize=True,
            return_dict=True, return_tensors="pt",
            enable_thinking=False).to(self.model.device)
        started = time.monotonic()
        try:
            output = self.model.generate(
                **inputs, max_new_tokens=512, do_sample=False)
        finally:
            self._torch.cuda.empty_cache()
        seconds = time.monotonic() - started
        answer = self.processor.decode(
            output[0, inputs["input_ids"].shape[1]:],
            skip_special_tokens=False).split("<|im_end|>")[0]
        return {"phrases": parse_phrases(answer), "seconds": round(seconds, 1)}


SPAN_MODEL_ID = "fastino/gliner2.5-small-v1"
SPAN_LABELS = ["physical object", "animal", "person", "clothing",
               "vehicle", "furniture", "food", "appliance"]


class SpanExtractor:
    """GLiNER 2.5 Small (74M, Apache 2.0): object spans from caption phrases.

    Measured 2026-12-13 against the grammar rules it replaces: precision/
    recall 0.79/0.79 vs 0.60/0.64 on the cases the rules broke, compounds
    preserved ("high chair", "drinking fountain"), no false concepts from
    verbs or adjectives. ~0.34 s/phrase on CPU; discovery samples about
    one frame per minute, so this is noise next to the ~30 s caption.
    Spans still need concepts.span_concept cleanup behind them.
    """

    def __init__(self) -> None:
        from gliner2 import AutoExtractor

        self.model = AutoExtractor.from_pretrained(SPAN_MODEL_ID)

    def spans(self, phrases: list[str]) -> list:
        """Spans with their GLiNER category preserved (concepts.Span)."""
        from .concepts import Span

        found: list[Span] = []
        for phrase in phrases:
            result = self.model.extract_entities(phrase, SPAN_LABELS)
            entities = result.get("entities", result) \
                if isinstance(result, dict) else result
            if isinstance(entities, dict):
                for category, group in entities.items():
                    found += [Span(e["text"] if isinstance(e, dict) else str(e),
                                   category) for e in group]
            else:
                found += [Span(e["text"] if isinstance(e, dict) else str(e))
                          for e in entities]
        return found


MAX_SAMPLED_FRAMES = 20


def discover(inputs, output, caption, extract, max_frames=MAX_SAMPLED_FRAMES, on_progress=None):
    """Sample frames, caption each, aggregate concepts. Returns the report.

    caption(image) -> phrases; extract(phrases) -> spans with category.
    Sampled frames are written to output/frames/ so the API can verify
    ambiguous concepts against the exact pixels the caption came from.
    One frame failing never sinks the job; it is recorded in failures.
    Only frames decoded and prepared for captioning are charged: a file
    that passes header checks but does not decode (truncated JPEG) is a
    failure, not a sampled frame. A frame that reaches captioning and
    fails there is charged — the work was attempted. If no frame reaches
    captioning the job fails and nothing is charged.

    The per-frame timing arrays use the same indices as the frame list. A
    skipped stage is None; attempted stages include time spent before errors.
    on_progress(stage, processed, total, failed) observes the loop, as in annotate.
    """
    import json
    from pathlib import Path

    from PIL import Image, ImageOps

    from . import frames
    from .concepts import aggregate_span_discoveries

    max_frames = max(1, min(MAX_SAMPLED_FRAMES, int(max_frames)))
    output = Path(output)
    (output / "frames").mkdir(parents=True, exist_ok=True)
    notify = on_progress or (lambda *_: None)
    started = time.monotonic()
    notify("extracting", 0, None, 0)
    select_started = time.monotonic()
    selected, failures, _duplicates, workdir = frames.select([inputs], max_frames)
    select_seconds = time.monotonic() - select_started
    # Match the frame indices in the report. None means the stage was skipped.
    caption_per_frame: list[float | None] = [None] * len(selected)
    extract_per_frame: list[float | None] = [None] * len(selected)
    per_frame_spans = []
    frame_names = []
    sampled = 0
    caption_failed = 0
    with workdir:
        if not selected:
            raise frames.InputError(f"no usable input: {failures}")
        total, frames_failed = len(selected), 0
        notify("discovering", 0, total, 0)
        for index, (path, source, _source_index, timestamp) in enumerate(selected):
            name = f"frames/frame_{index:03d}.jpg"
            try:
                with Image.open(path) as opened:
                    image = ImageOps.exif_transpose(opened).convert("RGB")
                    image.load()  # decode fully: verify() alone passes truncated files
            except Exception as error:  # never reached captioning: not counted
                failures.append({"source": source, "timestamp": timestamp,
                                 "frame": index,
                                 "error": f"{type(error).__name__}: {error}"})
                per_frame_spans.append([])
                frame_names.append(None)
                frames_failed += 1
                notify("discovering", index + 1, total, frames_failed)
                continue
            sampled += 1
            try:
                image.save(output / name, quality=90)
                caption_started = time.monotonic()
                try:
                    phrases = caption(image)
                finally:
                    caption_per_frame[index] = time.monotonic() - caption_started
                extract_started = time.monotonic()
                try:
                    per_frame_spans.append(extract(phrases))
                finally:
                    extract_per_frame[index] = time.monotonic() - extract_started
                frame_names.append(name)
            except Exception as error:  # reached captioning: counted, recorded
                caption_failed += 1
                failures.append({"source": source, "timestamp": timestamp,
                                 "frame": index,
                                 "error": f"{type(error).__name__}: {error}"})
                per_frame_spans.append([])
                frame_names.append(name if (output / name).exists() else None)
                frames_failed += 1
            notify("discovering", index + 1, total, frames_failed)
    if not sampled:
        raise frames.InputError(f"no frame could be decoded: {failures}")
    if caption_failed >= sampled:
        # Every frame that reached captioning failed there (e.g. GPU OOM):
        # that is our failure, not an empty scene. Fail the job so it
        # settles at $0 instead of keeping the discovery fee.
        raise frames.InputError(f"captioning failed on every frame: {failures}")
    notify("exporting", total, total, frames_failed)
    aggregate_started = time.monotonic()
    concepts = []
    for concept in aggregate_span_discoveries(per_frame_spans):
        concepts.append({
            "name": concept.name,
            "categories": concept.categories,
            "frames_seen": concept.frames_seen,
            "example_phrases": concept.example_phrases,
            "aliases": concept.aliases,
            "frame_indices": concept.frame_indices,
        })
    (output / "concepts.json").write_text(
        json.dumps({"concepts": concepts}, indent=2, ensure_ascii=False))
    finished = time.monotonic()
    timings = {
        "select_seconds": round(select_seconds, 2),
        "aggregate_seconds": round(finished - aggregate_started, 2),
        "total_seconds": round(finished - started, 2),
    }
    for stage, durations in (("caption", caption_per_frame), ("extract", extract_per_frame)):
        timings[f"{stage}_seconds"] = round(sum(d for d in durations if d is not None), 2)
        timings[f"{stage}_per_frame"] = [round(d, 2) if d is not None else None for d in durations]
    return {
        "kind": "discover",
        "timings": timings,
        "sampled_frames": sampled,
        "caption_failed": caption_failed,
        "images": sampled,
        "concepts": concepts,
        "frames": frame_names,
        "failures": failures,
    }
