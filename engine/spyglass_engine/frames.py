"""Input validation and frame selection. CPU only: nothing here needs a GPU."""

import json
import shutil
import subprocess
import tempfile
from bisect import bisect_right
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageChops, ImageStat

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
VIDEO_EXT = {".mp4", ".mov", ".mkv", ".webm", ".avi"}
MAX_SIDE = 8192
MAX_IMAGE_BYTES = 50 * 1024**2
MAX_VIDEO_BYTES = 2 * 1024**3
MAX_VIDEO_SECONDS = 2 * 3600


# Containers only: playlist formats would let an uploaded file make ffmpeg read other files.
CONTAINERS = "mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,avi"


class InputError(ValueError):
    pass


def collect(paths):
    """Expand files and directories into a sorted list of supported media."""
    found = []
    for path in map(Path, paths):
        if path.is_dir():
            found += sorted(p for p in path.rglob("*") if p.is_file() and not p.name.startswith(".") and p.suffix.lower() in IMAGE_EXT | VIDEO_EXT)
        elif path.is_file() and path.suffix.lower() in IMAGE_EXT | VIDEO_EXT:
            found.append(path)
        else:
            raise InputError(f"not a supported image, video or directory: {path}")
    if not found:
        raise InputError("no supported media found")
    return found


def check_image(path):
    if path.stat().st_size > MAX_IMAGE_BYTES:
        raise InputError(f"image larger than {MAX_IMAGE_BYTES} bytes")
    try:
        with Image.open(path) as image:
            image.verify()
        with Image.open(path) as image:
            width, height = image.size
    except Exception as error:
        raise InputError(f"unreadable image: {error}") from error
    if max(width, height) > MAX_SIDE:
        raise InputError(f"image side above {MAX_SIDE}px")


def probe_video(path):
    """(duration in seconds, frames per second); raises if this is not a readable video within limits."""
    if path.stat().st_size > MAX_VIDEO_BYTES:
        raise InputError(f"video larger than {MAX_VIDEO_BYTES} bytes")
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-protocol_whitelist", "file", "-format_whitelist", CONTAINERS, "-select_streams", "v:0",
         "-show_entries", "stream=width,height,avg_frame_rate:format=duration", "-of", "json", str(path.resolve())],
        capture_output=True, text=True, timeout=60)
    try:
        data = json.loads(result.stdout)
        stream, duration = data["streams"][0], float(data["format"]["duration"])
    except (ValueError, KeyError, IndexError) as error:
        raise InputError(f"unreadable video: {result.stderr.strip()[:200]}") from error
    if not 0 < duration <= MAX_VIDEO_SECONDS:
        raise InputError(f"video duration {duration:.0f}s outside 0-{MAX_VIDEO_SECONDS}s")
    if max(stream["width"], stream["height"]) > MAX_SIDE:
        raise InputError(f"video side above {MAX_SIDE}px")
    try:
        numerator, denominator = map(int, stream["avg_frame_rate"].split("/"))
        fps = numerator / denominator
    except (KeyError, ValueError, ZeroDivisionError):
        fps = 0
    return duration, fps if 0 < fps <= 1000 else 30.0


def sample_times(duration, max_frames, interval=None):
    """Timestamps at the centre of equal slices. An interval that would not fit max_frames is widened, so the
    whole video is covered rather than only its beginning."""
    wanted = max_frames if interval is None else max(1, int(duration / interval))
    count = min(max_frames, wanted)
    step = interval if interval is not None and wanted <= max_frames and interval <= duration else duration / count
    return [round((i + 0.5) * step, 3) for i in range(count)]


def extract(video, seconds, target):
    result = subprocess.run(
        ["ffmpeg", "-v", "error", "-protocol_whitelist", "file", "-format_whitelist", CONTAINERS, "-ss", str(seconds), "-i", str(video.resolve()),
         "-frames:v", "1", "-q:v", "2", "-y", str(target)],
        capture_output=True, text=True, timeout=120)
    return result.returncode == 0 and target.exists()


def frame_times(video, fps):
    """Presentation time of every frame, in order, on the clock that ffmpeg's -ss and select use.

    Read from the packets, so nothing is decoded. AVI stores no presentation times (with B-frames
    ffmpeg's are frames off), but its frame slots are evenly spaced: position is time there.
    """
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-protocol_whitelist", "file", "-format_whitelist", CONTAINERS, "-select_streams", "v:0",
         "-show_entries", "packet=pts_time,flags:format=start_time,format_name", "-of", "json", str(video.resolve())],
        capture_output=True, text=True, timeout=600)
    try:
        data = json.loads(result.stdout)
        packets = [p for p in data["packets"] if "D" not in p.get("flags", "")]  # D: decoded but never shown
        if data["format"]["format_name"] == "avi":
            times = [i / fps for i in range(len(packets))]
        else:
            start = float(data["format"].get("start_time", 0))
            times = sorted(float(p["pts_time"]) - start for p in packets if "pts_time" in p)
    except (ValueError, KeyError) as error:
        raise InputError(f"unreadable video: {result.stderr.strip()[:200]}") from error
    if not times:
        raise InputError("unreadable video: no frame timestamps")
    return times


def shown_at(frames, seconds):
    """Time of the frame on screen at `seconds`: the last one that has started."""
    return frames[max(0, bisect_right(frames, seconds + 1e-6) - 1)]


def _lookup(values, low, high):
    """values[selected_n] as an ffmpeg expression: a binary search, so each decoded frame costs O(log n)."""
    if high - low == 1:
        return f"{values[low]:.6f}"
    middle = (low + high) // 2
    return f"if(lt(selected_n\\,{middle})\\,{_lookup(values, low, middle)}\\,{_lookup(values, middle, high)})"


def _extract_single_pass(video, starts, targets, duration, fps):
    """Decode the video once, keeping the frames that start at `starts` (ascending, repeats allowed).

    These are the same frames a seek would return. (The fps filter is not used: it resamples and can
    repeat or shift frames; one eq() term per sample measured 39 s.) Returns False without keeping
    partial output when a frame is missing; the caller then seeks.
    """
    unique = sorted(set(starts))
    # 10 us of slack absorbs printing precision; frames are much further apart than that.
    expression = f"st(0\\,{_lookup([u - 0.00001 for u in unique], 0, len(unique))});gte(t\\,ld(0))*(isnan(prev_pts)+lt(prev_pts*TB\\,ld(0)))"
    if len(expression) > 120_000:  # the operating system limits the length of one argument
        return False
    filters = f"select='{expression}'"
    if video.suffix.lower() == ".avi":
        filters = f"setpts=N/({fps:.17g}*TB),{filters}"
    # Targets are "<prefix>_%06d.jpg" in one directory; ffmpeg writes the same pattern.
    pattern = str(targets[0].with_name(targets[0].name.rsplit("_", 1)[0] + "_%06d.jpg"))
    result = subprocess.run(
        ["ffmpeg", "-v", "error", "-protocol_whitelist", "file", "-format_whitelist", CONTAINERS,
         "-i", str(video.resolve()), "-vf", filters, "-vsync", "vfr",
         "-frames:v", str(len(unique)), "-q:v", "2", "-start_number", "0", "-y", pattern],
        capture_output=True, text=True, timeout=min(1500, max(180, 2 * duration)))
    written = targets[:len(unique)]
    if result.returncode != 0 or not all(target.exists() for target in written):
        for target in written:
            target.unlink(missing_ok=True)
        return False
    # Several samples can fall on one frame. Fill from the end so no source is overwritten before use.
    for index in range(len(starts) - 1, -1, -1):
        source = targets[bisect_right(unique, starts[index]) - 1]
        if source != targets[index]:
            shutil.copyfile(source, targets[index])
    return True


def extract_frames(video, times, targets, duration, fps):
    """Extract the frame on screen at each timestamp; returns one success flag per timestamp, in order.

    A single decode pass wins unless the sampling is so sparse that decoding the whole video costs
    more than seeking: at the measured rates (parallel seeks ~0.045 s/frame, single-pass decode
    ~4,400 fps at 720p) the crossover is roughly 200 video frames per sampled frame. Measured
    2026-12-13 on Modal (L4 container, 600 s 720p30, 500 frames): single pass ~4 s, against
    172.7 s for one seek per frame and 37.2 s for 16 parallel seeks. AVI always takes the single
    pass, because seeking in it lands on the wrong frame.
    """
    frames = frame_times(video, fps)
    starts = [shown_at(frames, seconds) for seconds in times]
    if video.suffix.lower() == ".avi" or (len(times) >= 8 and duration * fps <= 200 * len(times)):
        try:
            if _extract_single_pass(video, starts, targets, duration, fps):
                return [True] * len(times)
        except subprocess.TimeoutExpired:
            for target in targets:
                target.unlink(missing_ok=True)
    with ThreadPoolExecutor(min(8, len(times))) as pool:
        return list(pool.map(
            lambda pair: extract(video, f"{max(0, pair[0] - 0.00001):.6f}", pair[1]),
            zip(starts, targets)))


def thumbnail(path):
    with Image.open(path) as image:
        return image.convert("L").resize((64, 64))


def near_duplicate(a, b, threshold):
    """Mean absolute grey-level difference of two 64x64 thumbnails, 0-255."""
    return ImageStat.Stat(ImageChops.difference(a, b)).mean[0] < threshold


def select(paths, max_frames, interval=None, dedup=None):
    """Yield (image_path, source_name, source_index, timestamp) and collect failures and skips.

    Returns (frames, failures, duplicates_removed, workdir). Keep workdir alive while using frames.
    """
    workdir = tempfile.TemporaryDirectory(prefix="spyglass-")
    frames, failures, duplicates = [], [], 0
    media = collect(paths)
    videos = [p for p in media if p.suffix.lower() in VIDEO_EXT]
    images = len(media) - len(videos)
    per_video = max(1, (max_frames - images) // len(videos)) if videos else 0
    for source_index, source in enumerate(media):
        if len(frames) >= max_frames:
            failures.append({"source": source.name, "error": "skipped: max_frames reached"})
            continue
        try:
            if source.suffix.lower() in IMAGE_EXT:
                check_image(source)
                frames.append((source, source.name, source_index, None))
                continue
            last = None
            duration, fps = probe_video(source)
            # Never ask for more frames than the video has: the extra ones would be copies, and be charged.
            wanted = min(per_video, max_frames - len(frames), max(1, int(duration * fps + 1e-6)))
            times = sample_times(duration, wanted, interval)
            targets = [Path(workdir.name) / f"{source_index:05d}_{i:06d}.jpg" for i in range(len(times))]
            extracted = extract_frames(source, times, targets, duration, fps)
            for seconds, target, ok in zip(times, targets, extracted):
                if not ok:
                    failures.append({"source": source.name, "timestamp": seconds, "error": "frame extraction failed"})
                    continue
                if dedup is not None:
                    current = thumbnail(target)
                    if last is not None and near_duplicate(last, current, dedup):
                        duplicates += 1
                        continue
                    last = current
                frames.append((target, source.name, source_index, seconds))
        except (InputError, OSError, subprocess.TimeoutExpired) as error:
            failures.append({"source": source.name, "error": str(error)})
    return frames, failures, duplicates, workdir
