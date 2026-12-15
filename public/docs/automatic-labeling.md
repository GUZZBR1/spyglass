# Automatic labeling

spyglass labels a dataset in four steps. You give it the inputs and the object names. It returns the labels.

```bash
spyglass annotate ./clips --objects "hand" --frames 300 --max-cost 1.00
```

## The four steps

1. **Check the inputs.** Images must be 50 MB or less, with no side longer than 8192 px. Videos must be 2 GB or less and 2 hours or shorter. Unreadable files are listed in `report.json` under `failures`.
2. **Select frames.** Each video gives frames spread evenly across its length. With several videos, `--frames` is one shared budget split in proportion to each video's length, so every video is sampled at about the same time spacing. Images count as one frame each.
3. **Label each frame.** SAM 3 finds the named objects in the frame. Each frame is labeled on its own.
4. **Export.** The labels are written in the chosen format. See [Dataset generation](/docs/dataset-generation).

## Control the frames

| Option | Effect |
|---|---|
| `--frames N` | The most images for a job that contains video, counting any still images in it. Default: 100. Maximum: 2,000. A job of images only ignores it. |
| `--interval SECONDS` | The time between frames. Frames are never sampled more densely than this: a short video does not use up budget it cannot spend at this spacing, and the unused frames go to longer videos. If the interval would produce more frames than `--frames` across all the videos, spyglass widens the spacing evenly, so every video is still covered. |
| `--dedup DIFFERENCE` | Drop frames that look almost the same as the frame before. Lower values drop fewer frames. |

spyglass never asks for more frames than a video has. Extra frames would be copies, and you would pay for them.

When the `--frames` budget cannot cover the requested `--interval` across all the videos, the spacing widens evenly instead of covering only part of each video — and spyglass says so explicitly. The CLI warns before downloading the dataset, and `report.json` and `manifest.json` carry a `sampling` block with `requested_interval_seconds`, `effective_interval_seconds`, `interval_honoured`, the `reason` (`max_frames budget` when the authorised frame ceiling could not cover the interval), the budget and allocated frame counts, and a `per_source` breakdown with each video's duration, allocated frames and effective spacing. For example, a 1-second interval that the budget can only cover at 2-second spacing is reported as requested 1, effective 2, `interval_honoured: false`. A video shorter than the interval still contributes one frame and is not a violation. With no `--interval`, `requested_interval_seconds` and `interval_honoured` are `null` and the effective spacing is still reported.

## Failed inputs

A failed input does not stop the job. It is written to `report.json`:

```text
"failures": [
  {"source": "clip-03.mp4", "error": "..."}
]
```

The job fails only if every frame fails. Then nothing is charged for the labeling and the job reports `failed`.

## Limits

- Objects are labeled per frame. Nothing links the same object across frames.
- Every image with no detections is listed in `report.json` under `images_without_detections`. No detection does not prove that the object is absent.
