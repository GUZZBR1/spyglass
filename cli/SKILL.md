---
name: spyglass
description: Turn images or videos into annotated computer vision datasets (boxes and masks). Use when the user wants to label, annotate or segment their own media, build or extend a training dataset, or turn video into training data. You already have the project context; decide the details yourself and ask the user only about budget.
---

# Spyglass

Install (Node.js 20+): `npm install -g @spyglass-ai/cli`. If that fails with EEXIST, run `npm uninstall -g @spyglass/cli` first (old tarball install), then install again; sign-in is kept. Docs: https://spyglass-roan.vercel.app/docs.md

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
them, use them. If nothing in the project or conversation says what to label, do not ask:
discovery names them. `spyglass discover <input> --max-credits <approved-max> --json` captions up
to 20 sampled frames (10 credits each) and returns concepts with categories and frame counts;
`spyglass annotate <input> --objects auto ...` runs discovery and then labels the top concepts
within the same `--max-credits`. Pick from the discovered list yourself; never present a form.

Format: Spyglass exports only `coco`, `yolo` and `yolo-seg`. Within those, the project's
existing format wins over any default — `yolo-seg` if it trains YOLO segmentation, `yolo` for
detection-only, `coco` for a COCO project or when nothing exists yet. If the project uses
another format (Pascal VOC, for example), say so plainly and only present an annotate plan
when there is a viable conversion from one of the supported formats.
Frames: enough for diversity, not every frame — about 1 frame per second of video at most,
fewer for static scenes; `--dedup 2` drops near-identical frames.

One job takes at most 10 object names. Count the classes before estimating: if the project
has more, use a subset only when the project or the request delimits one. If the user needs
every class, say the limit plainly and propose batches only with a plan to merge the
annotations afterwards without losing classes or renumbering their IDs. Either way, exported
class IDs follow the order of `--objects`, not the project's IDs: before merging any output
into an existing dataset — one batch or several — check the exported class map and remap the
labels to the project's IDs, then verify the IDs in the final dataset.

## 2. Check access, then estimate

`spyglass whoami --json`. Exit 3 means not logged in: ask the user for their invite link and run
`spyglass join "<link>"`. Without a link they cannot use Spyglass; do not invent one.

`spyglass estimate <input> --objects "a,b" --format <project-format> --frames <frame-cap> --json` uploads nothing and
returns the most credits the job can use. With `--objects auto` it returns the discovery maximum,
the annotation maximum and the total; present the total. Run it before talking about cost, so the number you
present is real. Whatever sampling you choose here — `--frames`, and `--interval` or `--dedup`
when you use them, and the `--format` — repeat exactly in the annotate command; the CLI
defaults differ per run, and an estimate without the format does not validate it.

## 3. Ask once, about budget

Present the plan in one message: what will be uploaded, which objects, how many frames, the
maximum credits from the estimate, and where the dataset will land. Their yes covers that
upload and that spend. Pass that maximum as `--max-credits <approved-max>`; never raise it on
your own. A previous approval covers only the files and plan it named: if this job uploads
different or additional files, ask again, even when the budget was already approved.

## 4. Annotate

`spyglass annotate <input> --objects "a,b" --format <project-format> --frames <frame-cap> --max-credits <approved-max> --output ./dataset --json`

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
