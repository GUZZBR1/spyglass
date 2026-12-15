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
them, use them. Three modalities, pick by what the context gives you:

1. **Explicit** — the project or conversation names the classes:
   `annotate <input> --objects "a,b"`. No discovery needed.
2. **Agent-guided** (recommended when there is a contextual objective — the user wants
   *something specific out of* this media, but the exact class names should come from what
   is actually in it): run `discover` first, choose up to 10 classes yourself from its
   `candidates` using the objective, then `annotate --discovery-id <job> --objects "a,b"`.
   The discovery's uploaded media is reused server-side, so there is no second upload.
3. **Auto** — nothing names the classes and there is no specific objective:
   `annotate <input> --objects auto` with a single `--max-cost` cap. Discovery is included,
   and it labels up to 10 of the concepts found, chosen by frequency ranking alone.

Discovery captions up to 20 sampled frames and returns concepts with categories and frame
counts. Standalone `discover` is a paid job (flat $0.25 when it finds objects, $0 when it finds
nothing) that runs only after budget approval. Pick from the discovered list yourself; never
present a form.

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
you pay only for processed frames). After a discovery, `spyglass estimate --discovery-id <job>
--objects "a,b" --json` prices the agent-guided annotate leg with no input. With `--objects auto` it returns `max_cost_usd`, the amount to
authorize for the whole run, and `net_max_cost_usd`, the net maximum with
discovery included. Present the final cost, the upfront amount and the temporarily required balance from the
estimate `budget` fields — they differ whenever a discovery refund is in play (see the
agent-guided flow). Use `max_cost_usd` as the cap for that command. Run it before talking about cost, so the number you
present is real. Whatever sampling you choose here — `--frames`, and `--interval` or `--dedup`
when you use them, and the `--format` — repeat exactly in the annotate command; the CLI
defaults differ per run, and an estimate without the format does not validate it.

## 3. Ask once, about budget

Present the plan in one message: what will be uploaded, which objects, how many frames, the
maximum cost in dollars from the estimate (`max_cost_usd`), and where the dataset will land. Their yes covers that
upload and that spend. Pass that maximum as `--max-cost <approved-max>`; never raise it on
your own. A previous approval covers only the files and plan it named: if this job uploads
different or additional files, ask again, even when the budget was already approved.

### Agent-guided flow (discover, choose, annotate)

When the objective is contextual, discovery is the first step of the same approved plan, not
a separate question. If the user already authorised the objective and a budget that covers
discovery plus annotation, do not ask for human confirmation between the steps: run
discovery, choose the classes, and annotate, all inside the approved cap.

`spyglass discover <input> --max-cost 0.25 --json`

Discovery is included by default: the flat $0.25 is taken upfront, settled when discovery
completes, and refunded when the linked annotate job settles, so the final discovery cost
of a finished dataset is $0. An abandoned discovery (never annotated) still pays the
$0.25. `--standalone` opts out of the refund.

Four numbers, kept separate everywhere (estimate `budget` fields): the **final cost**, the
**upfront amount** taken from balance, the **balance temporarily required**, and the
**conditional refund**. Example: annotation priced at $0.10 after included discovery —
discovery takes $0.25 upfront, annotation reserves $0.10 before the refund lands, so $0.35
of balance is temporarily required, then $0.25 is refunded when the linked annotate settles
(completes, fails, or is cancelled after starting; not if cancelled while uploading, and
not if discovery is abandoned) and the final cost is $0.10. `--max-cost` caps the upfront
amount one command may take: `discover --max-cost 0.25` authorises that upfront fee, and
`annotate --discovery-id ... --max-cost <cap>` caps the annotate leg with the refund on
top. Before starting the flow, estimate it whole (`estimate <input> --objects auto` prices
both legs even if you then choose classes yourself) and do not start if the temporarily
required total exceeds what the user authorised having taken from balance, even when the
final cost is lower.

The output carries:

- `discovery_id` — pass it to annotate; the media is reused, nothing uploads again.
- `candidates[]` — every concept found, with `aliases`, `categories`, `frames_seen`,
  `example_phrases`, `verified` (`false` means checked and absent) and advisory
  `warnings` (`meta_or_stuff_term`, `part_term`, `contains_digit`, `fragment`,
  `unverified`, `contained_duplicate`). Warnings never block a class; they mark names to
  look at twice before spending one of the `max_classes` (10) slots.
- `suggested[]` — the current frequency ranking's top 10 (the same selection
  `--objects auto` makes). Start from it, then apply the objective: drop parts, stuff and
  irrelevant names, prefer the classes the project actually needs.
- `experimental_suggestion[]` — a warnings-first heuristic inspired by an offline sanity
  ranking, not an exact reproduction of it (`experimental_suggestion_note` says so). It is
  published for comparison only and does not replace `suggested`; treat it as a second
  opinion, not the default.
- `reusable`, `reusable_unavailable_reason` and `linked_annotate_job_id` — whether this
  discovery can still back an annotate, and if not, why (`linked_annotate_active`,
  `linked_annotate_completed`, `expired`, `not_completed`) and which annotate holds it.
- `expires_at` — authorisation to start a new annotate from this discovery ends 24 hours
  after creation; after that, discovery must run (and be paid) again. An annotate started
  in time keeps its inputs until it finishes plus retention, even past `expires_at`.

You may add concepts discovery did not find — the objective or project may name a class the
sampled frames missed. `--objects` is your final list of at most 10, discovered or not.

`spyglass annotate --discovery-id <discovery_id> --objects "bus,car" --format <project-format> --frames <frame-cap> --max-cost <approved-max> --output ./dataset --json`

One discovery backs one live or completed annotate job; a failed or cancelled annotate
frees it for a retry. If the discover response was lost (interruption, new session),
recover the candidates with `spyglass status <discovery_id> --json` instead of re-running
discovery. If the user approved only discovery, run it alone and stop: it makes no dataset.

## 4. Annotate

Before annotate, check that the output folder does not exist or is empty. If it is occupied, pick another one; never delete.

`spyglass annotate <input> --objects "a,b" --format <project-format> --frames <frame-cap> --max-cost <approved-max> --output ./dataset --json`

Agent-guided runs replace `<input>` with `--discovery-id <discovery_id>` (section 3): same
flags otherwise, no upload, and `--objects auto` is not allowed there — the classes are the
ones you chose. Repeating that command unchanged resumes the same job.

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
