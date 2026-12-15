# Object discovery

You do not have to name the objects. Point spyglass at a video or images and it discovers what is there, then labels it.

## Discover concepts

```bash
spyglass discover ./video.mp4 --max-cost 0.25
```

Discovery samples up to 20 frames (about one per minute of video), names the objects in each, and returns the concepts ranked by how many sampled frames they appear in, with their category and example phrases. Ambiguous concepts are verified visually; ones that are not actually present are dropped, and each concept is marked `verified` true or null.

Standalone discovery is a flat $0.25 per execution when it finds objects, sampling up to 20 frames, and $0 when it finds nothing.

## Label without naming

```bash
spyglass annotate ./video.mp4 --objects auto --frames 500 --max-cost 1.00
```

`--objects auto` runs discovery first, takes the top concepts, and labels the dataset with them. Discovery is included with annotation (up to 20 sampled frames, within a per-account daily limit): the $0.25 is held up front and refunded when the annotation completes, fails, times out, or is cancelled after queueing — but not when it is cancelled while still uploading, because discovery was already delivered, so that run costs $0.25. One `--max-cost` covers hold plus labeling; if it cannot, nothing runs and nothing is charged.

## Estimate first

```bash
spyglass estimate ./video.mp4 --objects auto --frames 500
```

The estimate shows the discovery maximum, the labeling maximum, and the total. It uploads nothing.
