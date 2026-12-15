# Quickstart

spyglass turns images and video into a labeled dataset of boxes and masks in COCO, YOLO or YOLO-seg. You need not name objects; [Object discovery](/docs/object-discovery) finds them.

Video or images → `estimate` → `annotate` → dataset. The tree is the yolo-seg example:

```tree
dataset/
├── data.yaml        class names, in order
├── images/          the selected frames
├── labels/          one text file per image
├── manifest.json    the job settings, and each image's source
└── report.json      counts and failures: read it before you train
```

With `--format coco`, annotations.json (boxes and masks) replaces data.yaml and labels/.

## Before you start

- Node.js 20 or newer. Check with `node --version`.
- Private beta: use your invite link, or [Request access](/#demo) if you have none.

## Two ways to start

- **With a coding agent.** Click **Copy for your agent** on this page and give it to your agent, or read [Documentation for AI agents](/docs/agents). Or use **View as Markdown** at the top of this page. The agent estimates the cost and asks you before it uploads a file or spends balance. Agents: follow https://spyglass-roan.vercel.app/skill.md, and do not upload or spend before the user approves.
- **By hand.** Follow the five steps below.

## 1. Install

```bash
npm install -g @spyglass-ai/cli
spyglass --version
```

Other install options, including Windows, are on [Installation](/docs/installation).

## 2. Sign in

```bash
spyglass join "<your invite link>"
```

```text
Logged in as you@example.com. Try: spyglass balance
```

## 3. Estimate

Check your balance:

```bash
spyglass balance
```

```text
$20.00 balance (video $0.10/min at 1 FPS, images $2 per 1,000)
```

`estimate` uploads nothing. It prints the most dollars the job can cost.

```bash
spyglass estimate ./video.mp4 --objects "hand,screwdriver" --frames 200
```

```text
Up to $0.34. Balance: $20.00. You pay only for processed frames.
```

The `--max-cost` in the next step is a cap in dollars: the job never costs more than that.

## 4. Annotate

`annotate` uploads the file, runs the job, and downloads the dataset to `./dataset`. `--max-cost` is required.

```bash
spyglass annotate ./video.mp4 \
  --objects "hand,screwdriver" \
  --frames 200 \
  --format yolo-seg \
  --max-cost 0.50 \
  --output ./dataset
```

Progress goes to stderr:

```text
job job_4f1c9a: up to $0.34 reserved
uploaded 1/1
job_4f1c9a: queued
job_4f1c9a: processing
job_4f1c9a: completed
downloaded 377/377
```

The final line goes to stdout:

```text
187 images, 412 objects in ./dataset. Used $0.31 in 94s.
```

The numbers on this page are examples. Your job prints its own.

To have the objects found for you, use `--objects auto` instead of a list. Discovery runs first and is included, but its $0.25 is held up front (refunded unless you cancel while the annotation is still uploading), so `--max-cost` must cover both. For the example above, raise it to `0.60`, or run `spyglass estimate ./video.mp4 --objects auto --frames 200` and use the total. See [Object discovery](/docs/object-discovery).

## 5. Read the output

- `images/` holds the selected frames, as JPEG.
- `labels/` and `data.yaml` are for YOLO and YOLO-seg. `annotations.json` is for COCO.
- `manifest.json` holds the job settings, and each image's source file and objects.
- `report.json` lists the counts, the failed inputs and the limitations of the run. **Read it before you train on the dataset.** Check `failures` and `images_without_detections` first.

See [Dataset generation](/docs/dataset-generation) for every file.

## Use JSON in scripts

`--json` prints JSON. From CLI 0.2.1, JSON is also automatic when stdout is not a terminal. The result is one JSON object on stdout; progress is JSON Lines on stderr.

```bash
spyglass annotate ./video.mp4 --objects "hand" --max-cost 0.50 --json > result.json
```

## Next steps

:::cards
::card[CLI reference](/docs/cli-reference)
Every command, option and exit code.
::card[Object extraction](/docs/object-extraction)
How the object names are read and what they can contain.
::card[Dataset generation](/docs/dataset-generation)
The files in each output folder and what they mean.
::card[Limits and errors](/docs/limits-and-errors)
File sizes, frame counts, job limits and error codes.
:::
