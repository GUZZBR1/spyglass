---
name: spyglass
description: Turn images or videos into annotated computer vision datasets (boxes and masks). Use when the user wants to label, annotate or segment their own media, build or extend a training dataset, or turn video into training data. You already have the project context; decide the details yourself and ask the user only about budget.
---

# Spyglass

Install (Node.js 20+): `npm install -g https://spyglass-roan.vercel.app/spyglass-cli.tgz`. Docs: https://spyglass-roan.vercel.app/docs.md

You are running inside the user's project. That project already says what the dataset should be.
Do not interrogate the user about details you can read or decide. The only questions that are
theirs are budget and the first upload of private files, and those are one question, asked once,
with numbers attached.

## 1. Read the context before asking anything

- Existing dataset or training code (`data.yaml`, COCO json, label folders, training config,
  README): its class names are the object names, its format is the output format.
- The conversation: what the user said they are building names the objects.
- File and folder names of the media itself.

Object names are short noun phrases (`hand`, `screwdriver`, `red car`). If the context names
them, use them. Only if nothing in the project or conversation says what to label, propose the
most plausible set from the media names and confirm that one point; never present a form.

Format: `yolo-seg` if the project trains YOLO segmentation, `yolo` for detection-only,
`coco` otherwise. Frames: enough for diversity, not every frame — about 1 frame per second of
video at most, fewer for static scenes; `--dedup 2` drops near-identical frames.

## 2. Check access, then estimate

`spyglass whoami --json`. Exit 3 means not logged in: ask the user for their invite link and run
`spyglass join "<link>"`. Without a link they cannot use Spyglass; do not invent one.

`spyglass estimate <input> --objects "a,b" --frames N --json` uploads nothing and returns the
most credits the job can use. Run it before talking about cost, so the number you present is
real.

## 3. Ask once, about budget

Present the plan in one message: what will be uploaded, which objects, how many frames, the
maximum credits from the estimate, and where the dataset will land. Their yes covers the upload
and the spend. Pass that maximum as `--max-credits`; never raise it on your own. If they already
approved a budget in this conversation, do not ask again.

## 4. Annotate

`spyglass annotate <input> --objects "a,b" --format coco --max-credits N --output ./dataset --json`

Exit codes: 0 done, 1 failed, 2 usage, 3 not logged in, 4 budget or credits, 5 still running.
If it exits 5 or is interrupted, resume with `spyglass download <job> --output ./dataset`;
never start a second job for the same work, it would spend credits twice. `spyglass status <job>
--json` and `spyglass jobs --json` inspect without spending.

## 5. Report what was decided

Read `report.json` in the output and summarize honestly: images produced, detections per class,
classes with zero detections, failures. Annotations are model output (SAM 3), not human
reviewed; no detection does not prove an object is absent. If a class came back empty, say so
and suggest the likely cause (name too specific, object absent, frames too sparse) instead of
silently delivering a dataset missing a class.
