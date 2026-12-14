"""The model is faked here on purpose: these tests cover everything around it."""

import json
import re
import subprocess

import numpy as np
import pytest
import supervision as sv
from PIL import Image
from pycocotools.coco import COCO

from spyglass_engine import frames
from spyglass_engine.pipeline import annotate


def _ffmpeg_major():
    """Major version of the ffmpeg on PATH, or None when it cannot be told."""
    try:
        banner = subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    match = re.search(r"ffmpeg version (?:n)?(\d+)\.", banner)
    return int(match.group(1)) if match else None


# The held-frame fixtures are built with the setts bitstream filter, which only
# exists in ffmpeg 5+. On an older toolchain the fixture itself cannot be built,
# so skip instead of failing: the failure would say nothing about the engine.
needs_setts = pytest.mark.skipif(
    (_ffmpeg_major() or 0) < 5, reason="fixture needs the setts bitstream filter (ffmpeg 5+)")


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


def test_extraction_falls_back_to_seeks_when_single_pass_misses(tmp_path, monkeypatch):
    video = tmp_path / "short.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=64x64:rate=10", "-t", "2",
                    "-pix_fmt", "yuv420p", str(video)], check=True)
    monkeypatch.setattr(frames, "_extract_single_pass", lambda *_: False)
    selected, failures, _, workdir = frames.select([video], 20)
    with workdir:
        assert len(selected) == 20 and not failures


def test_single_pass_extracts_the_centre_frames(tmp_path):
    # testsrc frames are all distinct, so hashes identify which frame was picked.
    import hashlib

    video = tmp_path / "counted.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=128x96:rate=25", "-t", "10",
                    "-pix_fmt", "yuv420p", str(video)], check=True)
    selected, failures, _, workdir = frames.select([video], 25)
    with workdir:
        assert len(selected) == 25 and not failures
        hashes = [hashlib.sha256(path.read_bytes()).hexdigest() for path, *_ in selected]
        assert len(set(hashes)) == 25
        # Every sample is the centre of its 0.4 s slice and must be that exact frame:
        # t=0.2 is frame 5 at 25 fps, t=0.6 frame 15, and so on.
        for i, digest in enumerate(hashes):
            direct = tmp_path / f"direct{i}.jpg"
            assert frames.extract(video, 0.2 + 0.4 * i, direct)
            assert digest == hashlib.sha256(direct.read_bytes()).hexdigest()


def test_single_pass_uses_the_sampled_timestamps_not_an_estimated_cadence(tmp_path):
    # 53 frames at 25 fps, one sample every 0.1 s: the last sample, 2.05 s, is frame 51.
    # Estimating the cadence from rounded timestamps (2.5 frames/sample, total 52.5)
    # used to deliver frame 50 under the 2.05 s label.
    import hashlib

    video = tmp_path / "fractional.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=128x96:rate=25", "-frames:v", "53",
                    "-pix_fmt", "yuv420p", str(video)], check=True)
    selected, failures, _, workdir = frames.select([video], 21, interval=0.1)
    with workdir:
        assert len(selected) == 21 and not failures
        assert selected[-1][3] == 2.05
        # Frame 51 sits at 51/25 = 2.04 s; seeking to 2.05 would land on frame 52.
        direct = tmp_path / "direct.jpg"
        assert frames.extract(video, 51 / 25, direct)
        last = hashlib.sha256(selected[-1][0].read_bytes()).hexdigest()
        assert last == hashlib.sha256(direct.read_bytes()).hexdigest()


def numbered_video(path, frames, rate, *options):
    # Each frame spells its own number in black and white blocks, so no other extraction is needed as a reference.
    raw = b"".join(bytes(255 if n >> (x // 16) & 1 else 0 for x in range(160)) * 16 for n in range(frames))
    subprocess.run(["ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", "gray", "-s", "160x16", "-r", rate, "-i", "-",
                    *options, "-pix_fmt", "yuv420p", str(path)], input=raw, check=True)


def number_of(path):
    with Image.open(path) as image:
        grey = image.convert("L")
        return sum((grey.getpixel((bit * 16 + 8, 8)) > 127) << bit for bit in range(10))


@pytest.mark.parametrize("sparse", [False, True])
@pytest.mark.parametrize("name, options", [("v.mp4", []), ("v.mkv", []), ("v.avi", []),
                                           ("gap.mp4", ["-vf", "select='not(between(n,100,103))'", "-fps_mode", "vfr"])])
def test_each_sample_gets_the_frame_on_screen(tmp_path, monkeypatch, name, options, sparse):
    from spyglass_engine import frames
    video = tmp_path / name
    numbered_video(video, 300, "30", *options)
    if sparse:  # take the per-frame seek path
        if name.endswith(".avi"):
            pytest.skip("AVI never seeks")
        monkeypatch.setattr(frames, "_extract_single_pass", lambda *_: False)
    # Just before, exactly on and just after a transition; two samples on one frame; a hole in the timeline.
    times = [0.0, 0.066, 0.067, 0.5, 0.999, 1.0, 1.001, 1.002, 3.4, 5.0, 9.999]
    targets = [tmp_path / f"00000_{i:06d}.jpg" for i in range(len(times))]
    assert all(frames.extract_frames(video, times, targets, 10.0, 30.0))
    shown = [n for n in range(300) if not (options and 100 <= n <= 103)]
    # Matroska stores whole milliseconds, so there a frame starts at its rounded time.
    start = (lambda n: round(n / 30, 3)) if name.endswith(".mkv") else (lambda n: n / 30)
    assert [number_of(t) for t in targets] == [max(n for n in shown if start(n) <= s + 1e-6) for s in times]


def test_large_avi_with_b_frames_is_extracted_in_batches_without_seeking(tmp_path, monkeypatch):
    from spyglass_engine import frames
    video = tmp_path / "long.avi"
    numbered_video(video, 5000, "25", "-c:v", "libx264")
    monkeypatch.setattr(frames, "extract", lambda *_: pytest.fail("seeked in an AVI"))
    times = frames.sample_times(200.0, 5000)
    targets = [tmp_path / f"00000_{i:06d}.jpg" for i in range(len(times))]
    assert all(frames.extract_frames(video, times, targets, 200.0, 25.0))
    assert [number_of(t) for t in targets] == [i % 1024 for i in range(5000)]  # the blocks hold ten bits


def test_avi_with_dropped_frames_keeps_their_time(tmp_path):
    from spyglass_engine import frames
    video = tmp_path / "dropped.avi"
    numbered_video(video, 150, "25", "-vf", "select='not(between(n,40,49))'", "-fps_mode", "vfr", "-c:v", "mjpeg")
    times = [1.5, 1.8, 4.5]  # before, inside and after the hole
    targets = [tmp_path / f"00000_{i:06d}.jpg" for i in range(len(times))]
    assert all(frames.extract_frames(video, times, targets, 6.0, 25.0))
    assert [number_of(t) for t in targets] == [37, 39, 112]


@pytest.mark.parametrize("count", [3, 20])  # seeks, then a single pass
def test_the_first_video_stream_is_the_one_extracted(tmp_path, monkeypatch, count):
    from spyglass_engine import frames
    first, second, video = tmp_path / "a.mp4", tmp_path / "b.mp4", tmp_path / "both.mp4"
    numbered_video(first, 90, "30")
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=gray:s=176x32:r=25:d=3", str(second)], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(first), "-i", str(second), "-map", "0:v", "-map", "1:v",
                    "-c", "copy", str(video)], check=True)
    times = [0.15 + 0.1 * i for i in range(count)]
    targets = [tmp_path / f"00000_{i:06d}.jpg" for i in range(count)]
    assert all(frames.extract_frames(video, times, targets, 3.0, 30.0))
    assert [number_of(t) for t in targets] == [int(s * 30 + 1e-6) for s in times]


@pytest.mark.parametrize("name, rate, options", [
    ("slow.avi", "1/2", ["-c:v", "mjpeg"]),
    ("slow.avi", "1/5", ["-c:v", "libx264"]),
    # Ten frames 5 ms apart, then 30 per second: closer together than the average rate can tell apart.
    ("burst.mp4", "30", ["-vf", "setpts='if(lt(N,10),N*0.005,N-9)/TB'", "-fps_mode", "vfr", "-enc_time_base", "1/1000"]),
])
def test_single_pass_keeps_every_selected_frame_on_any_clock(tmp_path, name, rate, options):
    from spyglass_engine import frames
    video = tmp_path / name
    numbered_video(video, 40 if name == "burst.mp4" else 12, rate, *options)
    starts, avi, _ = frames.frame_times(video, frames.probe_video(video)[1])
    targets = [tmp_path / f"00000_{i:06d}.jpg" for i in range(6)]
    wanted = list(range(6)) if avi else starts[:6]
    assert frames._extract_single_pass(video, wanted, targets, 60.0, avi)
    assert [number_of(t) for t in targets] == list(range(6))


@pytest.mark.parametrize("delay", [0, 2])
def test_only_the_span_with_pictures_is_sampled(tmp_path, delay):
    # Two seconds of video, six of audio: the video starts `delay` seconds in and ends long before the file.
    from spyglass_engine import frames
    silent, video = tmp_path / "silent.mp4", tmp_path / "long_audio.mp4"
    numbered_video(silent, 60, "30")
    subprocess.run(["ffmpeg", "-v", "error", "-itsoffset", str(delay), "-i", str(silent), "-f", "lavfi", "-i", "sine=duration=6",
                    "-c:v", "copy", str(video)], check=True)
    selected, failures, _, workdir = frames.select([video], 10)
    with workdir:
        assert failures == [] and len(selected) == 10
        assert [number_of(path) for path, *_ in selected] == [3 + 6 * i for i in range(10)]
        assert [seconds for *_, seconds in selected] == [round(delay + 0.1 + 0.2 * i, 3) for i in range(10)]


def test_every_frame_of_a_short_video_can_be_sampled(tmp_path):
    # The last timestamp prints as 0.983333, so a length rebuilt from it falls just short of one second.
    from spyglass_engine import frames
    video = tmp_path / "sixty.mp4"
    numbered_video(video, 60, "60")
    selected, failures, _, workdir = frames.select([video], 100)
    with workdir:
        assert failures == [] and [number_of(path) for path, *_ in selected] == list(range(60))


@needs_setts
@pytest.mark.parametrize("name", ["held.mp4", "held.mkv", "held.webm"])
def test_a_last_frame_held_on_screen_is_sampled(tmp_path, name):
    # Sixty frames in two seconds, then one that stays for a whole second.
    from spyglass_engine import frames
    source, video = tmp_path / ("source" + name[4:]), tmp_path / name
    numbered_video(source, 61, "30", *(["-c:v", "libvpx"] if name.endswith("webm") else ["-bf", "0"]))
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(source), "-c", "copy",
                    "-bsf:v", "setts=duration='if(gte(PTS*TB,1.999),1/TB,DURATION)'", str(video)], check=True)
    selected, failures, _, workdir = frames.select([video], 100, interval=1)
    with workdir:
        assert failures == [] and [number_of(path) for path, *_ in selected] == [15, 45, 60]


@needs_setts
@pytest.mark.parametrize("budget, interval", [(100, None), (50, None), (100, 0.05)])
def test_a_held_frame_is_exported_once(tmp_path, budget, interval):
    # Sixty frames in two seconds, then one that stays for a whole second: many samples land on it.
    from spyglass_engine import frames
    source, video = tmp_path / "source.mp4", tmp_path / "held.mp4"
    numbered_video(source, 61, "30", "-bf", "0")
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(source), "-c", "copy",
                    "-bsf:v", "setts=duration='if(gte(PTS*TB,1.999),1/TB,DURATION)'", str(video)], check=True)
    selected, failures, _, workdir = frames.select([video], budget, interval=interval)
    with workdir:
        numbers = [number_of(path) for path, *_ in selected]
        assert failures == [] and numbers == sorted(set(numbers)) and numbers[-1] == 60
        if interval is None:  # the whole budget goes to different frames
            assert len(numbers) == min(budget, 61)
        for number, (*_, seconds) in zip(numbers, selected):  # each label is a time its frame is on screen
            assert number / 30 - 1e-3 <= seconds and (number == 60 or seconds < (number + 1) / 30)


def test_spare_samples_take_the_nearest_free_frames():
    from spyglass_engine.frames import one_sample_per_frame
    # Frames every 0.1 s up to 0.9, one held until 5 s, then a few more.
    shown = [i / 10 for i in range(10)] + [5.0, 5.1]
    times = [0.05, 1.5, 2.5, 3.5]  # the last three all land on the held frame
    assert one_sample_per_frame(shown, times, spread=True) == [0.05, 0.8, 1.5, 5.0]
    assert one_sample_per_frame(shown, times, spread=False) == [0.05, 1.5]


def test_frames_less_than_a_millisecond_apart_are_each_exported_once(tmp_path):
    from spyglass_engine import frames
    video = tmp_path / "close.mp4"
    # Frames 1 and 2 start 0.4 ms apart; the last one stays up, so spare samples go looking for them.
    ticks = "if(eq(N,0),0,if(eq(N,1),334,if(eq(N,2),338,if(eq(N,9),20000,N*334))))"
    numbered_video(video, 10, "30", "-vf", f"settb=1/10000,setpts='{ticks}'", "-fps_mode", "vfr",
                   "-enc_time_base", "1/10000", "-video_track_timescale", "10000", "-bf", "0")
    selected, failures, _, workdir = frames.select([video], 100)
    with workdir:
        assert failures == [] and [number_of(path) for path, *_ in selected] == list(range(10))
