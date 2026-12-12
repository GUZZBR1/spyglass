# Spyglass

Let your agent see more. Turn hours of video into labeled datasets: name the objects, get boxes and masks
in COCO, YOLO detection or YOLO segmentation format.

## How it works

1. Bring images or video. Frames are sampled across each video; near duplicates can be removed.
2. SAM 3 finds the objects you name and proposes boxes and masks.
3. Download the dataset with a manifest and a report. Review it before you train.

## Access

Private beta, by invitation. No payments. To ask for access, use the "Request access" form, which opens an email draft, on https://spyglass-roan.vercel.app/ and say
what you want to annotate. You receive an invite link with credits (1 credit = 1 image).

```
npm install -g https://spyglass-roan.vercel.app/spyglass-cli.tgz
spyglass join "<your invite link>"
spyglass annotate ./video.mp4 --objects "hand,screwdriver" --frames 200 --format yolo-seg --max-credits 200
```

More: https://spyglass-roan.vercel.app/docs.md and https://spyglass-roan.vercel.app/skill.md
