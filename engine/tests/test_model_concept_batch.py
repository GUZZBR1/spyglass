"""Concept batching wiring, with a fake head: layout, not numerics.

The fake grounding head derives each concept's output only from that
concept's language features, so serial (one pass per concept) and batched
(one pass, text_ids=arange(N)) must yield identical detections in identical
order — that is the layout claim. Whether the real head's bf16 kernels drift
with batch shape is the GPU A/B's question (bench_concept_batch_modal.py),
not this test's.
"""

import contextlib
from collections import OrderedDict
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

from spyglass_engine.model import (
    Sam3, concept_batch_size, describe_concept_strategy, resolve_concept_chunk)


class FakeTensor:
    """Just enough tensor surface for model.py's post-processing, on numpy."""

    def __init__(self, array):
        array = np.asarray(array)
        self.array = array if array.dtype == bool else array.astype(float)

    @property
    def shape(self):
        return self.array.shape

    def detach(self):
        return self

    def sigmoid(self):
        return FakeTensor(1.0 / (1.0 + np.exp(-self.array)))

    def unsqueeze(self, dim):
        return FakeTensor(np.expand_dims(self.array, dim))

    def squeeze(self, dim):
        return FakeTensor(np.squeeze(self.array, axis=dim))

    def __mul__(self, other):
        return FakeTensor(self.array * other.array)

    __rmul__ = __mul__

    def __gt__(self, other):
        return FakeTensor(self.array > other)

    def __getitem__(self, key):
        if isinstance(key, FakeTensor):
            key = key.array
        return FakeTensor(self.array[key])

    def __iter__(self):
        return (FakeTensor(row) for row in self.array)

    def float(self):
        return self

    def __float__(self):
        return float(self.array)

    def cpu(self):
        return self

    def numpy(self):
        return self.array


def fake_torch():
    return SimpleNamespace(
        autocast=lambda *a, **k: contextlib.nullcontext(),
        inference_mode=contextlib.nullcontext,
        bfloat16=object(), long=object(),
        cat=lambda parts, dim: FakeTensor(np.concatenate([p.array for p in parts], axis=dim)),
        zeros=lambda n, device, dtype: FakeTensor(np.zeros(n)),
        arange=lambda n, device, dtype: FakeTensor(np.arange(n)),
        tensor=lambda data, device: FakeTensor(np.array(data, dtype=float)),
    )


CONCEPTS = ["cat", "remote", "couch", "dog", "person"]


def make_model(chunk):
    """Sam3 shell with a fake head; concept i is encoded as constant i+1."""
    model = object.__new__(Sam3)
    model.device = "cuda"  # placement is a no-op off CPU
    model.torch = fake_torch()
    model._language = OrderedDict()
    model._tokenizer = SimpleNamespace(encode=lambda text: text.split())
    model._dummy_prompt = None
    model._find_stages = {}
    model.concept_batch = chunk
    model._pixels = lambda image: object()
    model._encode_image = lambda pixels: {"backbone_fpn": object()}
    model._box_ops = SimpleNamespace(box_cxcywh_to_xyxy=lambda boxes: boxes)
    model._interpolate = lambda masks, size, mode, align_corners: masks
    calls = []

    def forward_text(concepts, device):
        value = CONCEPTS.index(concepts[0]) + 1.0
        return {"language_features": FakeTensor(np.full((32, 1, 4), value)),
                "language_mask": FakeTensor(np.zeros((1, 32))),
                "language_embeds": FakeTensor(np.full((32, 1, 8), value))}

    def forward_grounding(backbone_out, find_input, geometric_prompt, find_target):
        features = backbone_out["language_features"].array  # (32, N, 4)
        values = features[0, :, 0]  # concept value per batch slot
        calls.append({"slots": len(values),
                      "text_ids": list(find_input.text_ids.array),
                      "img_ids": list(find_input.img_ids.array),
                      "dummy_prompts": geometric_prompt})
        n, queries, height, width = len(values), 3, 6, 8
        logits = np.zeros((n, queries, 1))
        boxes = np.zeros((n, queries, 4))
        masks = np.full((n, queries, height, width), -4.0)
        for slot, value in enumerate(values):
            # Query 0 fires with a concept-specific score/box/mask; the rest
            # stay under threshold, like the real head's 200 queries.
            logits[slot, 0, 0] = value  # sigmoid(value) * sigmoid(0) > 0.5 iff value > ~0.88
            boxes[slot, 0] = [0.1 * value, 0.2, 0.3, 0.4]
            masks[slot, 0, : int(value), : int(value)] = 4.0
        return {"pred_logits": FakeTensor(logits),
                "presence_logit_dec": FakeTensor(np.full((n, 1), 2.0)),
                "pred_boxes": FakeTensor(boxes),
                "pred_masks": FakeTensor(masks)}

    model._forward_grounding = forward_grounding
    model._find_stage_factory = lambda **kw: SimpleNamespace(**kw)
    model.processor = SimpleNamespace(
        confidence_threshold=0.5,
        find_stage=SimpleNamespace(img_ids=FakeTensor([0.0]), text_ids=FakeTensor([0.0])),
        reset_all_prompts=lambda state: [state["backbone_out"].pop(k, None) for k in
                                         ("language_features", "language_mask", "language_embeds")],
        model=SimpleNamespace(
            backbone=SimpleNamespace(forward_text=forward_text),
            _get_dummy_prompt=lambda num_prompts=1: num_prompts))
    return model, calls


def summarise(detections):
    return [(d["class_id"], d["score"], tuple(d["box"]), int(d["mask"].sum()))
            for d in detections]


def test_batched_matches_serial_layout_and_order():
    image = Image.new("RGB", (8, 6))
    serial, serial_calls = make_model(chunk=1)
    expected = serial(image, CONCEPTS)
    assert [c["slots"] for c in serial_calls] == [1] * len(CONCEPTS)

    batched, batched_calls = make_model(chunk=None)  # all concepts, one pass
    got = batched(image, CONCEPTS)
    assert len(batched_calls) == 1
    assert batched_calls[0]["text_ids"] == list(range(len(CONCEPTS)))
    assert batched_calls[0]["img_ids"] == [0] * len(CONCEPTS)
    assert batched_calls[0]["dummy_prompts"] == len(CONCEPTS)
    assert summarise(got) == summarise(expected)
    assert [d["class_id"] for d in got] == list(range(len(CONCEPTS)))
    for a, b in zip(got, expected):
        assert np.array_equal(a["mask"], b["mask"])


def test_chunked_batching_keeps_class_ids():
    image = Image.new("RGB", (8, 6))
    serial, _ = make_model(chunk=1)
    expected = serial(image, CONCEPTS)
    chunked, calls = make_model(chunk=2)
    got = chunked(image, CONCEPTS)
    assert [c["slots"] for c in calls] == [2, 2, 1]
    assert summarise(got) == summarise(expected)


def test_single_concept_stays_serial_even_when_flag_on():
    model, calls = make_model(chunk=None)
    detections = model(Image.new("RGB", (8, 6)), ["cat"])
    assert [c["slots"] for c in calls] == [1]
    assert [d["class_id"] for d in detections] == [0]


def test_flag_parsing(monkeypatch):
    monkeypatch.delenv("SPYGLASS_CONCEPT_BATCH", raising=False)
    monkeypatch.delenv("SPYGLASS_CONCEPT_BATCH_SIZE", raising=False)
    assert concept_batch_size() == "adaptive"  # default: serial 1-2, batched 3+
    monkeypatch.setenv("SPYGLASS_CONCEPT_BATCH", "0")
    assert concept_batch_size() == 1  # kill switch: serial
    monkeypatch.setenv("SPYGLASS_CONCEPT_BATCH", "1")
    assert concept_batch_size() is None  # all concepts in one pass
    monkeypatch.setenv("SPYGLASS_CONCEPT_BATCH_SIZE", "4")
    assert concept_batch_size() == 4
    monkeypatch.setenv("SPYGLASS_CONCEPT_BATCH_SIZE", "1")
    assert concept_batch_size() == 1
    monkeypatch.setenv("SPYGLASS_CONCEPT_BATCH_SIZE", "junk")
    assert concept_batch_size() is None


def test_language_batch_rejects_unknown_keys():
    model, _ = make_model(chunk=None)
    model._language_outputs = lambda concept: {"language_features": FakeTensor(np.zeros((32, 1, 4))),
                                               "surprise": FakeTensor(np.zeros((1,)))}
    with pytest.raises(ValueError, match="surprise"):
        model._language_batch(["cat", "dog"])


def test_adaptive_selection(monkeypatch):
    monkeypatch.delenv("SPYGLASS_CONCEPT_BATCH_SIZE", raising=False)
    image = Image.new("RGB", (8, 6))
    for concepts, expected_slots in ((CONCEPTS[:1], [1]),
                                     (CONCEPTS[:2], [1, 1]),
                                     (CONCEPTS[:3], [3]),
                                     (CONCEPTS, [5])):
        model, calls = make_model(chunk="adaptive")
        detections = model(image, concepts)
        assert [c["slots"] for c in calls] == expected_slots
        assert [d["class_id"] for d in detections] == list(range(len(concepts)))
    assert resolve_concept_chunk("adaptive", 2) == 1
    assert resolve_concept_chunk("adaptive", 10) == 10
    assert resolve_concept_chunk(1, 10) == 1  # kill switch path
    monkeypatch.setenv("SPYGLASS_CONCEPT_BATCH_SIZE", "4")
    assert resolve_concept_chunk("adaptive", 10) == 4


def test_strategy_record_resolves_the_path_taken(monkeypatch):
    monkeypatch.delenv("SPYGLASS_CONCEPT_BATCH_SIZE", raising=False)
    # Adaptive default: the record, not the setting, says serial vs batched.
    assert describe_concept_strategy("adaptive", 2) == {
        "mode": "serial", "setting": "adaptive", "concepts": 2,
        "chunk_size": 1, "passes_per_frame": 2}
    assert describe_concept_strategy("adaptive", 5) == {
        "mode": "batched", "setting": "adaptive", "concepts": 5,
        "chunk_size": 5, "passes_per_frame": 1}
    # Kill switch and forced batched, including the 1-concept corner.
    assert describe_concept_strategy(1, 5)["mode"] == "serial"
    assert describe_concept_strategy(1, 5)["passes_per_frame"] == 5
    assert describe_concept_strategy(None, 1) == {
        "mode": "serial", "setting": None, "concepts": 1,
        "chunk_size": 1, "passes_per_frame": 1}
    # Chunking is part of the record: cap 2 over 5 concepts = 3 passes.
    assert describe_concept_strategy(2, 5) == {
        "mode": "batched", "setting": 2, "concepts": 5,
        "chunk_size": 2, "passes_per_frame": 3}
    monkeypatch.setenv("SPYGLASS_CONCEPT_BATCH_SIZE", "4")
    capped = describe_concept_strategy("adaptive", 10)
    assert (capped["chunk_size"], capped["passes_per_frame"]) == (4, 3)


def test_call_stamps_last_concept_strategy(monkeypatch):
    monkeypatch.delenv("SPYGLASS_CONCEPT_BATCH_SIZE", raising=False)
    model, _ = make_model(chunk="adaptive")
    model(Image.new("RGB", (8, 6)), CONCEPTS[:2])
    assert model.last_concept_strategy["mode"] == "serial"
    model(Image.new("RGB", (8, 6)), CONCEPTS)
    assert model.last_concept_strategy == {
        "mode": "batched", "setting": "adaptive", "concepts": 5,
        "chunk_size": 5, "passes_per_frame": 1}
