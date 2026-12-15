from spyglass_engine.discover import parse_phrases

ANSWER = (
    "<p>Two tabby cats</p><|mt_start|><|mt_0123|><|mt_0456|><|mt_end|> "
    "are sleeping side-by-side on <p>a bright pink couch</p>"
    "<|mt_start|><|mt_0789|><|mt_0011|><|mt_end|>. "
    "<p>its striped tail</p><|mt_start|><|mt_0222|><|mt_0333|><|mt_end|>"
)


def test_parse_phrases_keeps_phrases_drops_mask_tokens():
    assert parse_phrases(ANSWER) == [
        "Two tabby cats", "a bright pink couch", "its striped tail",
    ]


def test_parse_phrases_empty_answer():
    assert parse_phrases("A plain caption with no grounding.") == []


def test_discover_job_samples_captions_and_aggregates(tmp_path):
    import json

    from PIL import Image

    from spyglass_engine.concepts import Span
    from spyglass_engine.discover import discover

    inputs = tmp_path / "in"
    inputs.mkdir()
    for name in ("a.jpg", "b.jpg"):
        Image.new("RGB", (32, 32), "red").save(inputs / name)
    captions = iter([["two cats", "a couch"], ["a cat", "fried chicken wings"]])
    spans = {
        "two cats": [Span("two cats", "animal")],
        "a couch": [Span("a couch", "furniture")],
        "a cat": [Span("a cat", "animal")],
        "fried chicken wings": [Span("fried chicken wings", "food")],
    }
    report = discover(inputs, tmp_path / "out",
                      caption=lambda image: next(captions),
                      extract=lambda phrases: [s for p in phrases for s in spans[p]],
                      max_frames=20)
    assert report["kind"] == "discover"
    assert report["sampled_frames"] == 2
    assert report["images"] == report["sampled_frames"] == 2
    by_name = {c["name"]: c for c in report["concepts"]}
    assert by_name["cat"]["frames_seen"] == 2
    assert by_name["cat"]["categories"] == {"animal": 2}
    assert by_name["cat"]["frame_indices"] == [0, 1]
    assert by_name["fried chicken wing"]["categories"] == {"food": 1}
    assert (tmp_path / "out" / "frames" / "frame_000.jpg").exists()
    saved = json.loads((tmp_path / "out" / "concepts.json").read_text())
    assert {c["name"] for c in saved["concepts"]} == set(by_name)


def test_discover_job_frame_failures_keep_stage_timings(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from PIL import Image

    from spyglass_engine import discover
    from spyglass_engine.concepts import Span

    inputs = tmp_path / "in"
    inputs.mkdir()
    for name in ("a.jpg", "b.jpg", "c.jpg", "d.jpg"):
        Image.new("RGB", (32, 32), "blue").save(inputs / name)
    elapsed_ms = 0
    frame = -1
    monkeypatch.setattr(discover, "time",
                        SimpleNamespace(monotonic=lambda: elapsed_ms / 1000))

    def caption(image):
        nonlocal elapsed_ms, frame
        frame += 1
        elapsed_ms += 12_000 if frame == 0 else 4
        if frame == 0:
            raise RuntimeError("caption exploded")
        return ["a dog"]

    def extract(phrases):
        nonlocal elapsed_ms
        elapsed_ms += 8_000 if frame == 1 else 4
        if frame == 1:
            raise RuntimeError("extract exploded")
        return [Span("a dog", "animal")]

    report = discover.discover(inputs, tmp_path / "out", caption=caption,
                               extract=extract, max_frames=20)
    assert report["sampled_frames"] == 4
    assert report["caption_failed"] == 2
    assert [(c["name"], c["frame_indices"]) for c in report["concepts"]] == [
        ("dog", [2, 3]),
    ]
    assert [(f["frame"], f["error"]) for f in report["failures"]] == [
        (0, "RuntimeError: caption exploded"), (1, "RuntimeError: extract exploded"),
    ]
    assert report["timings"] == {
        "select_seconds": 0,
        "aggregate_seconds": 0,
        "total_seconds": 20.02,
        "caption_seconds": 12.01,
        "extract_seconds": 8.01,
        "caption_per_frame": [12, 0, 0, 0],
        "extract_per_frame": [None, 8, 0, 0],
    }


def _truncated_jpeg(path):
    """Passes Image.verify() (header intact) but fails full decode."""
    import io
    import random

    from PIL import Image

    rng = random.Random(1)
    image = Image.new("RGB", (100, 100))
    image.putdata([(rng.randrange(256),) * 3 for _ in range(10000)])
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=90)
    data = buffer.getvalue()
    path.write_bytes(data[: len(data) // 2])


def test_discover_truncated_image_is_not_counted(tmp_path):
    from PIL import Image

    from spyglass_engine.concepts import Span
    from spyglass_engine.discover import discover

    inputs = tmp_path / "in"
    inputs.mkdir()
    _truncated_jpeg(inputs / "a.jpg")
    Image.new("RGB", (32, 32), "red").save(inputs / "b.jpg")
    captioned = []

    def caption(image):
        captioned.append(image)
        return ["a cat"]

    report = discover(inputs, tmp_path / "out", caption=caption,
                      extract=lambda phrases: [Span("a cat", "animal")],
                      max_frames=20)
    assert report["sampled_frames"] == 1, "only the decoded frame is sampled/charged"
    assert report["images"] == report["sampled_frames"] == 1
    assert len(captioned) == 1
    assert [c["name"] for c in report["concepts"]] == ["cat"]
    assert len(report["failures"]) == 1
    assert report["failures"][0]["source"] == "a.jpg"
    failed_index = report["failures"][0]["frame"]
    for stage in ("caption", "extract"):
        durations = report["timings"][f"{stage}_per_frame"]
        assert len(durations) == len(report["frames"])
        assert durations[failed_index] is None
        assert durations[1 - failed_index] is not None


def test_discover_no_decodable_frame_fails_without_charge(tmp_path):
    import pytest

    from spyglass_engine import frames
    from spyglass_engine.discover import discover

    inputs = tmp_path / "in"
    inputs.mkdir()
    _truncated_jpeg(inputs / "a.jpg")
    captioned = []
    with pytest.raises(frames.InputError):
        discover(inputs, tmp_path / "out",
                 caption=lambda image: captioned.append(image) or ["a cat"],
                 extract=lambda phrases: [], max_frames=20)
    assert captioned == [], "captioning never ran, so the job fails uncharged"


def test_discover_all_caption_failures_fail_the_job_uncharged(tmp_path):
    from PIL import Image

    from spyglass_engine.discover import discover

    inputs = tmp_path / "in"
    inputs.mkdir()
    Image.new("RGB", (32, 32), "blue").save(inputs / "a.jpg")
    Image.new("RGB", (32, 32), "green").save(inputs / "b.jpg")

    def caption(image):
        raise RuntimeError("caption exploded")

    # Every frame failing in captioning is our failure (e.g. GPU OOM),
    # not an empty scene: the job fails and settles at $0.
    import pytest

    from spyglass_engine import frames

    with pytest.raises(frames.InputError, match="captioning failed on every frame"):
        discover(inputs, tmp_path / "out", caption=caption,
                 extract=lambda phrases: [], max_frames=20)


def test_discover_skipped_files_do_not_fail_empty_discovery(tmp_path):
    from PIL import Image

    from spyglass_engine.discover import discover

    inputs = tmp_path / "in"
    inputs.mkdir()
    Image.new("RGB", (32, 32), "blue").save(inputs / "a.jpg")
    Image.new("RGB", (32, 32), "green").save(inputs / "b.jpg")

    # One frame captioned fine with zero concepts; the second file is
    # skipped by the frame cap and recorded in failures by selection.
    # That is an empty discovery, not a captioning failure.
    report = discover(inputs, tmp_path / "out",
                      caption=lambda image: ["nothing here"],
                      extract=lambda phrases: [], max_frames=1)
    assert report["sampled_frames"] == 1
    assert report["concepts"] == []
