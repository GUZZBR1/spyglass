# Quickstart

Spyglass turns images and video into a labeled dataset: boxes and masks, in COCO, YOLO or YOLO-seg format. You do not have to name the objects; discovery finds them. See [Object discovery](/docs/object-discovery).

## Install

Requires Node.js 20 or newer.

```bash
npm install -g @spyglass-ai/cli
spyglass --version
```

```text
0.2.x
```

## Sign in

Spyglass is in private beta. Use the invite link you received.

```bash
spyglass join "<your invite link>"
```

```text
Logged in as you@example.com. Try: spyglass balance
```

## Check your balance

```bash
spyglass balance
```

```text
$20.00 balance (video $0.10/min at 1 FPS, images $2 per 1,000)
```

## Estimate before you upload

`estimate` uploads nothing. It prints the most dollars the job can cost.

```bash
spyglass estimate ./video.mp4 --objects "hand,screwdriver" --frames 200
```

```text
Up to $0.333334. Balance: $20.00. You pay only for processed frames.
```

## Annotate

`annotate` uploads the file, runs the job, and downloads the dataset to `./dataset`. `--max-cost` is required. The job never costs more than that number of dollars.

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
job job_4f1c9a: up to $0.333334 reserved
uploaded 1/1
job_4f1c9a: queued
job_4f1c9a: processing
job_4f1c9a: completed
downloaded 377/377
```

The final line goes to stdout:

```text
187 images, 412 objects in ./dataset. Used $0.311667 in 94s.
```

## Read the output

```text
dataset/
├── data.yaml
├── images/
│   ├── 000001.jpg
│   └── …
├── labels/
│   ├── 000001.txt
│   └── …
├── manifest.json
└── report.json
```

`report.json` lists the counts, the images without detections, the failed inputs and the limitations of the run. Read it before you train on the dataset. See [Dataset generation](/docs/dataset-generation).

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
