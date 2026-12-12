"""The model is faked here on purpose: these tests cover everything around it."""

import json
import subprocess

import numpy as np
import pytest
import supervision as sv
from PIL import Image
from pycocotools.coco import COCO

from spyglass_engine import frames
from spyglass_engine.pipeline import annotate


def fake(image, concepts):
    width, height = image.size
    mask = np.zeros((height, width), bool)
    mask[10:30, 20:60] = True
    return [{"class_id": 0, "score": 0.9, "box": [20.0, 10.0, 60.0, 30.0], "mask": mask}]


@pytest.fixture
def images(tmp_path):
    folder = tmp_path / "in"
    folder.mkdir()
    for name in ("a.png", "b.png"):
        Image.new("RGB", (100, 80), "white").save(folder / name)
    return folder


def test_coco_is_readable_and_keeps_coordinates(images, tmp_path):
    report = annotate([images], ["hand", "screwdriver"], tmp_path / "out", fake, "coco")
    coco = COCO(tmp_path / "out" / "annotations.json")
    first = coco.loadAnns(coco.getAnnIds(imgIds=1))[0]
    assert first["bbox"] == [20, 10, 40, 20]
    assert coco.annToMask(first).sum() == 800
    assert report["objects_per_class"] == {"hand": 2, "screwdriver": 0}
    loaded = sv.DetectionDataset.from_coco(str(tmp_path / "out"), str(tmp_path / "out" / "annotations.json"))
    assert loaded.classes == ["hand", "screwdriver"]


@pytest.mark.parametrize("fmt", ["yolo", "yolo-seg"])
def test_yolo_is_readable_by_an_independent_reader(images, tmp_path, fmt):
    out = tmp_path / "out"
    annotate([images], ["hand"], out, fake, fmt)
    loaded = sv.DetectionDataset.from_yolo(str(out / "images"), str(out / "labels"), str(out / "data.yaml"),
                                           force_masks=fmt == "yolo-seg")
    for _, _, detections in loaded:
        np.testing.assert_allclose(detections.xyxy[0], [20, 10, 60, 30], atol=1.5)


def test_video_frames_are_sampled_and_deduplicated(tmp_path):
    video = tmp_path / "still.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=gray:s=128x96:d=4", str(video)], check=True)
    report = annotate([video], ["hand"], tmp_path / "all", fake, max_frames=4)
    assert report["images"] == 4
    times = [i["timestamp"] for i in json.loads((tmp_path / "all" / "manifest.json").read_text())["images"]]
    assert times == [0.5, 1.5, 2.5, 3.5]
    deduped = annotate([video], ["hand"], tmp_path / "few", fake, max_frames=4, dedup=2)
    assert (deduped["images"], deduped["near_duplicates_removed"]) == (1, 3)


def test_bad_input_is_reported_not_hidden(images, tmp_path):
    (images / "broken.jpg").write_bytes(b"not an image")
    report = annotate([images], ["hand"], tmp_path / "out", fake)
    assert report["images"] == 2 and report["failures"][0]["source"] == "broken.jpg"


def test_limits_apply_before_the_model_runs(images, tmp_path):
    def never(*_):
        raise AssertionError("model must not run")

    for kwargs in ({"concepts": []}, {"concepts": ["x"] * 11}, {"max_frames": 0}, {"fmt": "voc"}):
        call = {"concepts": ["hand"], **kwargs}
        with pytest.raises(frames.InputError):
            annotate([images], call.pop("concepts"), tmp_path / "out", never, **call)


def test_model_failure_on_every_frame_is_an_error(images, tmp_path):
    def broken(*_):
        raise RuntimeError("out of memory")

    with pytest.raises(RuntimeError, match="every frame failed"):
        annotate([images], ["hand"], tmp_path / "out", broken)


def test_preselected_frames_are_reused_without_decoding_twice(images, tmp_path, monkeypatch):
    selection = frames.select([images], 2)

    def unexpected_select(*_args, **_kwargs):
        raise AssertionError("pipeline should use the supplied selection")

    monkeypatch.setattr(frames, "select", unexpected_select)
    report = annotate([images], ["hand"], tmp_path / "out", fake, selection=selection)
    assert report["images"] == 2


def test_playlist_disguised_as_video_is_refused(tmp_path):
    from spyglass_engine import frames

    (tmp_path / "evil.mp4").write_text("#EXTM3U\n#EXT-X-TARGETDURATION:1\n#EXTINF:1,\n/etc/hostname\n#EXT-X-ENDLIST\n")
    with pytest.raises(frames.InputError):
        frames.probe_video(tmp_path / "evil.mp4")


def test_interval_covers_the_whole_video_and_stays_inside_it():
    from spyglass_engine.frames import sample_times

    capped = sample_times(3600, 100, interval=1)
    assert len(capped) == 100 and capped[-1] > 3500
    assert sample_times(10, 100, interval=30) == [5.0]
    assert sample_times(10, 100, interval=4) == [2.0, 6.0]


def test_asking_for_more_frames_than_exist_gives_each_frame_once(tmp_path):
    import hashlib

    from spyglass_engine import frames

    video = tmp_path / "short.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=64x64:rate=10", "-t", "2",
                    "-pix_fmt", "yuv420p", str(video)], check=True)
    selected, failures, _, workdir = frames.select([video], 100)
    with workdir:
        assert len(selected) == 20 and not failures
        assert len({hashlib.sha256(path.read_bytes()).hexdigest() for path, *_ in selected}) == 20
