# Spyglass

Let your agent see more. Turn any video into a labeled dataset: Spyglass discovers the objects, then labels them with boxes and masks
in COCO, YOLO detection or YOLO segmentation format.

## How it works

1. Bring images or video. Frames are sampled across each video; near duplicates can be removed.
2. Spyglass discovers what is there (or finds the objects you name) and SAM 3 proposes boxes and masks.
3. Download the dataset with a manifest and a report. Review it before you train.

## Access

Private beta, by invitation. No payments. To ask for access, use the "Email us for access" button on https://spyglass-roan.vercel.app/ and say
what you want to annotate. You receive an invite link with $20 of free processing balance. Video is $0.10/min at 1 FPS, images $2 per 1,000.

```
npm install -g @spyglass-ai/cli
spyglass join "<your invite link>"
spyglass annotate ./video.mp4 --objects auto --frames 200 --format yolo-seg --max-cost 1.00
```

More: https://spyglass-roan.vercel.app/docs.md and https://spyglass-roan.vercel.app/skill.md
