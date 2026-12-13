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
        messages = [{"role": "user", "content": [
            {"type": "image", "image": image},
            {"type": "text", "text": PROMPT},
        ]}]
        inputs = self.processor.apply_chat_template(
            messages, add_generation_prompt=True, tokenize=True,
            return_dict=True, return_tensors="pt",
            enable_thinking=False).to(self.model.device)
        started = time.monotonic()
        output = self.model.generate(
            **inputs, max_new_tokens=512, do_sample=False)
        seconds = time.monotonic() - started
        answer = self.processor.decode(
            output[0, inputs["input_ids"].shape[1]:],
            skip_special_tokens=False).split("<|im_end|>")[0]
        return {"phrases": parse_phrases(answer), "seconds": round(seconds, 1)}
