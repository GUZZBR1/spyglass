---
name: spyglass
description: Turn images or videos into annotated computer vision datasets (boxes and masks). Use when the user wants to label, annotate or segment their own media, build or extend a training dataset, or turn video into training data. You already have the project context; decide the details yourself and ask the user only about budget.
---

# spyglass

Install the official CLI package (Node.js 20+): `npm install -g @spyglass-ai/cli`.
Docs: https://spyglass-roan.vercel.app/docs.md · Auth: https://spyglass-roan.vercel.app/docs/authentication.md
API base: https://api.spyglass-ai.workers.dev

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
discovery names them. Discovery captions up to 20 sampled frames and returns concepts with
categories and frame counts. For a dataset, prefer `annotate --objects auto` with a single
`--max-cost` cap: discovery is included, and it labels up to 10 of the concepts found.
Standalone `discover` is a paid job (flat $0.25 when it finds objects, $0 when it finds
nothing) that runs only after budget approval. Pick from
the discovered list yourself; never present a form.

Format: spyglass exports only `coco`, `yolo` and `yolo-seg`. Within those, the project's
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
`spyglass join "<link>"`. The invite link is a secret: do not repeat it in the conversation, do not save it in a project file, do not commit it. Without an invite, stop and point to the site's access request at https://spyglass-roan.vercel.app/. Do not invent one.

`spyglass estimate <input> --objects "a,b" --format <project-format> --frames <frame-cap> --json` uploads nothing and
returns the most dollars the job can cost (video $0.10/min at 1 FPS, images $2 per 1,000;
you pay only for processed frames). With `--objects auto` it returns `max_cost_usd`, the amount to
authorize for the whole run, and `net_max_cost_usd`, the net maximum with
discovery included. Present the net cost and maximum authorized; use
`max_cost_usd` as the cap. Do not explain internal reservation mechanics. Run it before talking about cost, so the number you
present is real. Whatever sampling you choose here — `--frames`, and `--interval` or `--dedup`
when you use them, and the `--format` — repeat exactly in the annotate command; the CLI
defaults differ per run, and an estimate without the format does not validate it.

## 3. Ask once, about budget

Present the plan in one message: what will be uploaded, which objects, how many frames, the
maximum cost in dollars from the estimate (`max_cost_usd`), and where the dataset will land. Their yes covers that
upload and that spend. Pass that maximum as `--max-cost <approved-max>`; never raise it on
your own. A previous approval covers only the files and plan it named: if this job uploads
different or additional files, ask again, even when the budget was already approved.

### Discovery only

If the user approved only discovery, run it alone. It makes no dataset. Use its concepts as the
object names in section 2. It can return more than 10 concepts: pick at most 10, leaving out parts
and irrelevant names.

`spyglass discover <input> --max-cost <approved-max> --json`

## 4. Annotate

Before annotate, check that the output folder does not exist or is empty. If it is occupied, pick another one; never delete.

`spyglass annotate <input> --objects "a,b" --format <project-format> --frames <frame-cap> --max-cost <approved-max> --output ./dataset --json`

Exit codes: 0 done, 1 failed, 2 usage, 3 not logged in, 4 budget or balance, 5 still running.
If it exits 5 with explicit object names, resume with `spyglass download <job> --output ./dataset`.
With `--objects auto`, repeat the same annotate command instead: the job ID in the error can be
the discovery job, which has no dataset.
If it is interrupted, repeat the same annotate command with every flag unchanged, including
`--output` and `--max-cost`: it resumes the same job and is not charged twice. Changing a flag,
or repeating after a failed or cancelled job, starts a new paid job. If the job ID is lost,
recover it with `spyglass jobs --json`; never start a second job for the same work.
Results are kept 24 hours after the job ends, so download soon; after that, a repeat starts a
new job that is charged again. `spyglass status <job> --json` inspects without spending.

### Watching a job run

`annotate` takes minutes, and many agent shells show nothing until a command ends. If yours can run
a command in the background and read its output, run `annotate` there with `--progress json` and
read the new lines from time to time. Otherwise let it finish. To look at a job from another shell,
`spyglass status <job> --json` costs nothing.

`job.progress` lines carry `stage`, `frames_processed`, `frames_total`, `frames_failed` and
`progress` (0 to 1, or null while the total is unknown). `frames_processed` includes failed frames;
`frames_labeled` does not. Tell the user when the stage changes or progress moves by a quarter or
more, never for every line, and never invent a percentage or a time left. For example:

`spyglass — Labeling frames ■■■■■■□□□□ 30/50 · 60%`

Stopping or killing the command does not cancel the job: resume it with the same command, or stop
it for good with `spyglass cancel <job>` (cancelling charges $0 in any state).

A `job.reconnecting` line means the connection dropped, not that the job failed: do not start another.

## 5. Report what was decided

Read `report.json` in the output and summarize honestly: images produced, detections per class,
classes with zero detections, failures. Annotations are model output (SAM 3), not human
reviewed; no detection does not prove an object is absent. If a class came back empty, say so
and suggest the likely cause (name too specific, object absent, frames too sparse) instead of
silently delivering a dataset missing a class.

## 6. Optional: audit the merged dataset

A raw Spyglass delivery is unsplit: check `split.evaluation_ready` in
`report.json` or `manifest.json` before training or evaluating — it is
`false`, with `split.sources` counting delivered images per source. Split by
source before quoting validation metrics. Within one delivery, group frames by
manifest `source_index` (the file name in `source` may repeat). Different
files can originate from the same recording or session: group those together
too when known. A source count above one does not establish independence;
`split.source_count: 1` cannot form an internal validation set by source.
Indices are local to each delivery. Earlier deliveries without `split` are
unsplit too.

After integrating a delivery into an existing dataset — remapped class IDs, merged folders,
your own train/val split — you may audit the result with
[labelint](https://github.com/lehuuchinh/labelint-rust), an independent dataset linter:
`pip install labelint==0.15.0` (the version tested by Spyglass), then `labelint lint <data.yaml-or-coco.json> --deep`. It is optional,
never required, and most useful exactly there, where leakage between splits, duplicate or
conflicting boxes, and labels a trainer silently drops actually occur.

On a raw Spyglass delivery, investigate these findings before deciding they are expected:
`split-leakage` is expected only when train and val point to the same images directory
and the finding describes that shared directory. Other leakage needs investigation. COCO
`area-mismatch` can occur because `area` is mask pixels rather than box area; verify it
against the decoded segmentation mask before accepting it. Do not use an automatic split
to turn one video's frames into train and validation and call the resulting metrics honest.
