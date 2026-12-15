"""Concept discovery: SAMTok-v2 names what is in a frame.

The model writes a dense grounded caption with each object phrase wrapped
in ``<p>...</p>`` followed by mask tokens. We keep only the phrases: the
mask count is unreliable (measured 101 masks for 8 phrases on one COCO
image, 2026-12-13) and masks are SAM 3's job anyway. Phrases go through
``concepts.aggregate_discoveries`` to become concept names.
"""

from __future__ import annotations

import os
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


CAPTION_BATCH_SIZE = 8


def caption_batch_size(env=None) -> int:
    """Frames per captioning pass, from SPYGLASS_CAPTION_BATCH.

    Default (unset or "0"): 1, the previous production path (bf16, one
    frame at a time). "1" opts in to 8; any other integer > 1 caps the
    chunk size. Measured 2026-12-15 on a Kaggle T4, same 20 street
    frames: fp16 batch 8 = 66.4 s vs fp16 batch 1 = 348.5 s (5.25x),
    concept equivalence vs fp16 batch 1 recall 0.965 / precision 0.962,
    and heterogeneous left-padding validated against batch 1
    (0.888 / 0.926; right padding reproduced the corruption, 0.449).
    BUT the pre-declared fp16-vs-bf16 equivalence gate FAILED
    (fp16 batch 8 vs bf16 batch 1 exact-phrase recall 0.713 /
    precision 0.727 against a 0.85 threshold; head-noun agreement
    0.830 — captions name similar objects in different words). So the
    batched fp16 path ships opt-in, not default-on, until that
    tradeoff is accepted or closed. Equivalence between
    configurations is not discovery quality against ground truth.
    """
    raw = (os.environ if env is None else env).get(
        "SPYGLASS_CAPTION_BATCH", "").strip()
    if raw in ("", "0"):
        return 1
    if raw == "1":
        return CAPTION_BATCH_SIZE
    try:
        size = int(raw)
    except ValueError:
        return 1
    return size if size > 1 else 1


def caption_dtype_name(capability, env=None) -> str:
    """Captioner dtype for a GPU compute capability (major, minor).

    T4 (sm75) has no bf16 tensor cores: PyTorch emulates bf16, measured
    25.10 s/frame vs fp16 17.80 s/frame batch 1 (2026-12-15). Ampere+
    (L4 sm89 included) runs bf16 natively, so bf16 stays there — fp16 is
    not forced where bf16 is native without evidence. Explicit override:
    SPYGLASS_CAPTION_DTYPE=fp16|bf16. The batch kill switch
    (SPYGLASS_CAPTION_BATCH=0) also restores bf16 unless the dtype is
    overridden explicitly, so one flag returns to the old path whole.
    """
    env = os.environ if env is None else env
    override = env.get("SPYGLASS_CAPTION_DTYPE", "").strip().lower()
    if override in ("fp16", "float16"):
        return "float16"
    if override in ("bf16", "bfloat16"):
        return "bfloat16"
    if caption_batch_size(env) == 1:
        return "bfloat16"
    return "float16" if tuple(capability) < (8, 0) else "bfloat16"


class Discoverer:
    """SAMTok-v2-2B loaded once; caption sampled frames in batches.

    Default path: bf16, one frame at a time, ~30 s/frame
    warm on a Modal T4 (2026-12-13). Batched path: 8 frames per pass,
    fp16 on pre-Ampere GPUs (T4), bf16 where native; 3.32 s/frame
    measured on a Kaggle T4 over 20 frames (2026-12-15), VRAM peak
    3.90 GB vs 3.09 GB sequential fp16. Discovery runs on sampled
    frames only, never on every labeled frame.
    """

    def __init__(self) -> None:
        import torch
        from transformers import AutoModelForImageTextToText, AutoProcessor

        self._torch = torch
        self.batch_size = caption_batch_size()
        capability = (torch.cuda.get_device_capability()
                      if torch.cuda.is_available() else (0, 0))
        self.dtype_name = caption_dtype_name(capability)
        self.model = AutoModelForImageTextToText.from_pretrained(
            MODEL_ID, dtype=getattr(torch, self.dtype_name),
            device_map="auto").eval()
        self.processor = AutoProcessor.from_pretrained(MODEL_ID)
        # Decoder-only generation pads on the left. The tokenizer default
        # is "right" and generation_config.pad_token_id is None: with
        # right padding, shorter rows in a heterogeneous batch end in
        # pads and generation starts from a pad position, duplicating /
        # corrupting tokens (measured 2026-12-15; uniform-size frames
        # hide it because nothing gets padded).
        self.processor.tokenizer.padding_side = "left"

    @staticmethod
    def _prepare(image):
        # Cap the frame before the processor: visual tokens scale with
        # pixels, and a full-resolution frame OOMs the T4 (measured
        # 13.6/14.6 GiB in production) where smaller frames fit.
        # Concepts do not need full res.
        if max(image.size) > 1024:
            image = image.copy()
            image.thumbnail((1024, 1024))
        return image

    def _generate(self, images) -> list[dict]:
        """One generate() pass over images; phrases per image, in order."""
        tokenizer = self.processor.tokenizer
        tokenizer.padding_side = "left"  # defensive: see __init__
        messages = [[{"role": "user", "content": [
            {"type": "image", "image": self._prepare(image)},
            {"type": "text", "text": PROMPT},
        ]}] for image in images]
        inputs = self.processor.apply_chat_template(
            messages, add_generation_prompt=True, tokenize=True,
            return_dict=True, return_tensors="pt", padding=True,
            enable_thinking=False).to(self.model.device)
        started = time.monotonic()
        try:
            output = self.model.generate(
                **inputs, max_new_tokens=512, do_sample=False,
                pad_token_id=tokenizer.pad_token_id)
        finally:
            self._torch.cuda.empty_cache()
        # Amortized per frame: a chunk's wall time divided by its size.
        seconds = (time.monotonic() - started) / len(images)
        prompt_len = inputs["input_ids"].shape[1]
        results = []
        for row in range(len(images)):
            answer = self.processor.decode(
                output[row, prompt_len:],
                skip_special_tokens=False).split("<|im_end|>")[0]
            results.append({"phrases": parse_phrases(answer),
                            "seconds": round(seconds, 1)})
        return results

    def caption(self, image) -> dict:
        return self._generate([image])[0]

    def caption_batch(self, images) -> list[dict]:
        """Caption images in chunks of batch_size, order preserved.

        A chunk that fails (e.g. OOM on heterogeneous sizes) falls back
        to one frame at a time on the same model; a frame that still
        fails is reported as {"phrases": None, "error": ...} so the
        caller records it as a per-frame failure instead of losing the
        whole job to an optimisation.
        """
        results = []
        for start in range(0, len(images), self.batch_size):
            chunk = images[start:start + self.batch_size]
            try:
                results.extend(self._generate(chunk))
            except Exception:
                for image in chunk:
                    try:
                        results.append(self.caption(image))
                    except Exception as error:
                        results.append({
                            "phrases": None,
                            "seconds": 0,
                            "error": f"{type(error).__name__}: {error}",
                        })
        return results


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


def discover(inputs, output, caption, extract, max_frames=MAX_SAMPLED_FRAMES, on_progress=None, caption_batch=None):
    """Sample frames, caption each, aggregate concepts. Returns the report.

    caption(image) -> phrases; extract(phrases) -> spans with category.
    caption_batch(images) -> [{"phrases", "seconds", optional "error"}]
    captions all decoded frames in chunks when given (Discoverer.
    caption_batch); per-frame caption timings are then amortized chunk
    times. Without it, frames are captioned one at a time as before.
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
        decoded = []  # (index, source, timestamp, image) that reached captioning
        resolved = 0  # progress count, monotonic even when captioning is batched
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
                resolved += 1
                notify("discovering", resolved, total, frames_failed)
                continue
            sampled += 1
            per_frame_spans.append([])
            frame_names.append(name)
            decoded.append((index, source, timestamp, image))
            try:
                image.save(output / name, quality=90)
            except Exception as error:  # reached captioning stage: counted
                caption_failed += 1
                failures.append({"source": source, "timestamp": timestamp,
                                 "frame": index,
                                 "error": f"{type(error).__name__}: {error}"})
                decoded.pop()
                if not (output / name).exists():
                    frame_names[index] = None
                frames_failed += 1
                resolved += 1
                notify("discovering", resolved, total, frames_failed)
        if caption_batch is not None:
            # One batched pass over every decoded frame (chunked inside).
            results = (caption_batch([image for *_meta, image in decoded])
                       if decoded else [])
        else:
            # Legacy path: caption and extract interleaved per frame.
            results = []
            for index, _source, _timestamp, image in decoded:
                caption_started = time.monotonic()
                try:
                    phrases = caption(image)
                except Exception as error:
                    phrases = None
                    results.append({"phrases": None,
                                    "error": f"{type(error).__name__}: {error}"})
                finally:
                    caption_per_frame[index] = time.monotonic() - caption_started
                if phrases is not None:
                    extract_started = time.monotonic()
                    try:
                        per_frame_spans[index] = extract(phrases)
                        results.append({"phrases": phrases, "extracted": True})
                    except Exception as error:
                        results.append({"phrases": phrases, "extracted": False,
                                        "error": f"{type(error).__name__}: {error}"})
                    finally:
                        extract_per_frame[index] = time.monotonic() - extract_started
        for (index, source, timestamp, _image), result in zip(decoded, results, strict=True):
            if caption_batch is not None:
                caption_per_frame[index] = result.get("seconds", 0)
            if result.get("phrases") is None:  # reached captioning: counted
                caption_failed += 1
                failures.append({"source": source, "timestamp": timestamp,
                                 "frame": index,
                                 "error": result.get("error", "caption failed")})
                frames_failed += 1
                resolved += 1
                notify("discovering", resolved, total, frames_failed)
                continue
            if result.get("extracted") is False:
                caption_failed += 1
                failures.append({"source": source, "timestamp": timestamp,
                                 "frame": index, "error": result["error"]})
                frames_failed += 1
            elif not result.get("extracted"):
                extract_started = time.monotonic()
                try:
                    per_frame_spans[index] = extract(result["phrases"])
                except Exception as error:
                    caption_failed += 1
                    failures.append({"source": source, "timestamp": timestamp,
                                     "frame": index,
                                     "error": f"{type(error).__name__}: {error}"})
                    frames_failed += 1
                finally:
                    extract_per_frame[index] = time.monotonic() - extract_started
            resolved += 1
            notify("discovering", resolved, total, frames_failed)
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
