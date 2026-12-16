# Known limitations

These limits are part of every job. `report.json` repeats the ones that apply to the run.

## The labels come from a model

- Annotations are model output. A person did not review them.
- SAM 3 can miss objects and can label things that are not there.
- Check a sample of each dataset before you train.

## No detection does not prove absence

An image with no detections only means that SAM 3 found no object with the names you gave. It does not prove that the object is absent.

## Objects are not tracked across frames

Each frame is labeled on its own. The same object in two frames gets two independent labels. A track ID is not provided.

## Frames are sampled

spyglass does not label every frame of a video. It samples frames evenly, or at the `--interval` you set. Objects that appear between two sampled frames can be missed.

## The `data.yaml` split

Every delivery is one unsplit set: YOLO and YOLO-seg `data.yaml` uses the same images for `train` and `val`, and `split.evaluation_ready` is `false` in `manifest.json` and `report.json` (COCO included). Frames from one video look alike, so a random split leaks information between the two sets. Group by `source_index` within each delivery before you evaluate; `split.sources` counts delivered images per source, and a single source cannot form an internal validation set by source. Separate files may come from the same recording or session: group them together when known. Multiple source files do not by themselves establish independence.

## Polygons are lossy in `yolo-seg`

One polygon per object cannot represent every mask exactly. Disconnected parts are joined with narrow seams that add pixels; holes are filled; parts too small to be a polygon are dropped. The magnitude — pixels added and removed, holes filled, components dropped — is in the `polygon_conversion` block of `report.json` and `manifest.json`. COCO RLE keeps the exact mask.

## Inputs

- Web pages are not supported. Use a direct link to a media file.
- Large videos are limited to 2 GB and 2 hours. See [Limits and errors](/docs/limits-and-errors).
- Only the listed image and video formats are accepted.

## Data that must not be uploaded

Do not upload patient information, or any data you are not allowed to share. spyglass does not claim a compliance certification, such as HIPAA or GDPR.

## Service

- spyglass is in private beta, by invitation. There is no uptime commitment.
- A job can wait in the queue before it runs.
- Results are deleted 24 hours after a job completes.
