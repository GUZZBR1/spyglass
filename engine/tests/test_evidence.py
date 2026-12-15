"""Evidence phase 0: preserve what did not survive, change nothing else.

Gate corpus: fixtures/evidence_gate_corpus.json is the 2026-12-15
semantic-audit B3 material (544 preserved caption phrases: street20 +
coco20 real, three hand-written specialized synthetics; GLiNER spans
re-extracted on CPU with the production schema) with the concepts the
pre-evidence pipeline produced for it (b3-raw-A_current.json, itself
validated by exact reproduction of the preserved production concepts:
85/85 street, 161/161 COCO). The gate is identity: concepts computed
with evidence recording must equal the expected concepts field for
field, in order, on every corpus. Any divergence fails here instead of
being absorbed as a behaviour change.
"""

import json
from pathlib import Path

import pytest

from spyglass_engine.concepts import (
    DROP_REASONS,
    Span,
    aggregate_span_discoveries,
    aggregate_span_discoveries_with_evidence,
    evidence_relations,
    span_concept,
)
from spyglass_engine.discover import _evidence

CORPUS = json.loads(
    (Path(__file__).parent / "fixtures" / "evidence_gate_corpus.json").read_text())


def _concept_dicts(concepts):
    return [{
        "name": c.name,
        "aliases": c.aliases,
        "categories": c.categories,
        "example_phrases": c.example_phrases,
        "frame_indices": c.frame_indices,
        "frames_seen": c.frames_seen,
    } for c in concepts]


@pytest.mark.parametrize("corpus", sorted(CORPUS))
def test_gate_concepts_identical_on_b3_corpus(corpus):
    data = CORPUS[corpus]
    frames = [[Span(text, category, index) for text, category, index in frame]
              for frame in data["spans"]]
    concepts, records = aggregate_span_discoveries_with_evidence(frames)
    assert _concept_dicts(concepts) == data["expected_concepts"]
    # The plain aggregate (every existing caller) is the same list.
    assert _concept_dicts(aggregate_span_discoveries(frames)) == data["expected_concepts"]
    # Every input span is recorded exactly once, in order, with a fate:
    # a surviving concept or a structured drop reason, never both/neither.
    assert [len(r) for r in records] == [len(f) for f in frames]
    names = {c.name for c in concepts}
    for frame_records in records:
        for record in frame_records:
            assert (record["concept"] is None) != (record["dropped_reason"] is None)
            if record["concept"] is not None:
                assert record["concept"] in names
            else:
                assert record["dropped_reason"] in DROP_REASONS


def test_gate_evidence_counts_match_b3_measurements():
    # B3 measured: street 5 hard drops / 24 phrases without spans,
    # COCO 6 / 22 (9.2% of real phrases). Evidence must recount them.
    expected = {"street20": (260, 362, 5, 24), "coco20": (239, 288, 6, 22)}
    for corpus, (phrases, spans, dropped, without) in expected.items():
        data = CORPUS[corpus]
        frames = [[Span(text, category, index) for text, category, index in frame]
                  for frame in data["spans"]]
        concepts, records = aggregate_span_discoveries_with_evidence(frames)
        evidence = _evidence(data["frames"], records, set(),
                              [c.name for c in concepts])
        assert evidence["version"] == 1
        assert evidence["counts"] == {
            "frames": 20, "phrases": phrases, "spans": spans,
            "dropped_spans": dropped, "phrases_without_spans": without,
        }
        assert evidence["verifier_rejections"] == []
        # Original phrases preserved verbatim, frame by frame.
        assert [f["phrases"] for f in evidence["frames"]] == data["frames"]


def test_drop_reasons_name_the_rule_that_fired():
    cases = {
        "robot arm": "part_head",
        "gripper fingers": "part_head",
        "blonde hair": "part_head",
        "red": "attribute_head",
        "curled up": "phrasal_tail",
        "sleeping": "ing_verb",
        "housing": "ing_verb",
        "": "empty_after_cleanup",
    }
    for span, reason in cases.items():
        assert span_concept(span) is None, span
        _concepts, records = aggregate_span_discoveries_with_evidence([[Span(span)]])
        assert records[0][0]["dropped_reason"] == reason, span
    # Truncated/short heads normalize first, then drop in aggregation:
    # both facts survive ("IC" -> "ic" -> dropped), as B1 measured.
    concepts, records = aggregate_span_discoveries_with_evidence(
        [[Span("IC"), Span("M3"), Span("PCB")]])
    assert [c.name for c in concepts] == ["pcb"]
    assert [(r["normalized"], r["dropped_reason"]) for r in records[0]] == [
        ("ic", "truncated_or_short_head"),
        ("m3", "truncated_or_short_head"),
        ("pcb", None),
    ]


def test_span_records_keep_transformation_and_consolidation():
    frames = [[
        Span("red traffic light", "physical object", 0),
        Span("man", "person", 1),
        Span("stove", "appliance", 2),
        Span("stove top", "appliance", 2),
    ]]
    concepts, records = aggregate_span_discoveries_with_evidence(frames)
    assert [c.name for c in concepts] == ["person", "stove top", "traffic light"]
    by_text = {r["text"]: r for r in records[0]}
    # Attribute removal is visible: original span -> normalized -> concept.
    assert by_text["red traffic light"]["normalized"] == "traffic light"
    assert by_text["red traffic light"]["concept"] == "traffic light"
    # Synonym consolidation: normalized keeps the pre-synonym name.
    assert by_text["man"]["normalized"] == "man"
    assert by_text["man"]["concept"] == "person"
    # Stove refinement: the bare span now points at the surviving concept.
    assert by_text["stove"]["normalized"] == "stove"
    assert by_text["stove"]["concept"] == "stove top"


def test_relations_are_suggestions_never_merges():
    relations = evidence_relations(["bus", "city bus", "traffic light", "light"])
    assert relations == [
        {"type": "subtype_of", "source": "city bus", "target": "bus",
         "basis": "head_noun"},
        {"type": "subtype_of", "source": "traffic light", "target": "light",
         "basis": "head_noun"},
    ]
    assert evidence_relations(["bus", "car"]) == []


def test_discover_report_preserves_evidence_without_exposing_it(tmp_path):
    from PIL import Image

    from spyglass_engine.discover import discover

    inputs = tmp_path / "in"
    inputs.mkdir()
    for name in ("a.jpg", "b.jpg"):
        Image.new("RGB", (32, 32), "red").save(inputs / name)
    captions = iter([
        ["a silver city bus", "the robot arm", "lush green trees"],
        ["a bus", "a red traffic light"],
    ])
    spans = {
        "a silver city bus": [Span("silver city bus", "vehicle")],
        "the robot arm": [Span("robot arm", "physical object")],
        "lush green trees": [],  # extractor found nothing: phrase preserved
        "a bus": [Span("bus", "vehicle")],
        "a red traffic light": [Span("red traffic light", "physical object")],
    }

    def extract(phrases):
        return [Span(s.text, s.category, index)
                for index, phrase in enumerate(phrases) for s in spans[phrase]]

    report = discover(inputs, tmp_path / "out",
                      caption=lambda image: next(captions),
                      extract=extract, max_frames=20)
    # Concepts exactly as before evidence existed; subtypes stay separate.
    assert [c["name"] for c in report["concepts"]] == [
        "bus", "city bus", "traffic light"]
    evidence = report["evidence"]
    assert evidence["version"] == 1
    assert evidence["counts"] == {
        "frames": 2, "phrases": 5, "spans": 4,
        "dropped_spans": 1, "phrases_without_spans": 1,
    }
    first, second = evidence["frames"]
    assert first["phrases"] == ["a silver city bus", "the robot arm",
                                 "lush green trees"]
    assert first["phrases_without_spans"] == [2]
    dropped = [s for s in first["spans"] if s["dropped_reason"]]
    assert [(s["text"], s["dropped_reason"], s["phrase_index"]) for s in dropped] == [
        ("robot arm", "part_head", 1)]
    assert second["spans"][1]["text"] == "red traffic light"
    assert second["spans"][1]["concept"] == "traffic light"
    assert evidence["relations"] == [
        {"type": "subtype_of", "source": "city bus", "target": "bus",
         "basis": "head_noun"}]
    assert evidence["verifier_rejections"] == []
    # concepts.json is a delivered artifact: no evidence in it.
    saved = json.loads((tmp_path / "out" / "concepts.json").read_text())
    assert set(saved) == {"concepts"}


def test_discover_evidence_marks_failed_frames_honestly(tmp_path):
    from PIL import Image

    from spyglass_engine.discover import discover

    inputs = tmp_path / "in"
    inputs.mkdir()
    for name in ("a.jpg", "b.jpg", "c.jpg"):
        Image.new("RGB", (32, 32), "blue").save(inputs / name)
    calls = iter(["caption-fail", "extract-fail", "ok"])

    def caption(image):
        mode = next(calls)
        if mode == "caption-fail":
            raise RuntimeError("caption exploded")
        return [mode]

    def extract(phrases):
        if phrases == ["extract-fail"]:
            raise RuntimeError("extract exploded")
        return [Span("dog", "animal", 0)]

    report = discover(inputs, tmp_path / "out", caption=caption,
                      extract=extract, max_frames=20)
    frames = report["evidence"]["frames"]
    # No caption: phrases unknown, not an empty list.
    assert frames[0]["phrases"] is None
    assert frames[0]["phrases_without_spans"] is None
    # Caption kept, extraction failed: phrases preserved, span coverage
    # honestly unknown instead of "every phrase had no span".
    assert frames[1]["phrases"] == ["extract-fail"]
    assert frames[1]["spans"] == []
    assert frames[1]["phrases_without_spans"] is None
    assert frames[2]["phrases_without_spans"] == []
