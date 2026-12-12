"""Input validation and frame selection. CPU only: nothing here needs a GPU."""

import json
import subprocess
import tempfile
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
            for i, seconds in enumerate(sample_times(duration, wanted, interval)):
                target = Path(workdir.name) / f"{source_index:05d}_{i:06d}.jpg"
                if not extract(source, round(max(0, seconds - 1 / fps), 3), target):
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
