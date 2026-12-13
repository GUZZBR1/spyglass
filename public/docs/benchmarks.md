# Benchmarks

Spyglass measured its labeling quality on COCO val2017 (50 images, fixed seed 42, ground-truth category prompts, 342 instances; methodology and raw result in `benchmarks/` in the repository):

| Metric | Result |
|---|---|
| Instance recall at mask IoU ≥ 0.5 | 77.2% |
| Mean mask IoU of matched instances | 0.82 |
| Precision at IoU ≥ 0.5 | 66.7% |
| Recall, small / medium / large objects | 68.6% / 79.8% / 85.1% |

Small sample, and prompts were the correct categories, so this measures labeling given correct concepts — not end-to-end automatic discovery. Concept discovery on 25 of the images named 41.5% of the ground-truth categories (exact-string match; synonyms count as misses).

## What Spyglass records for each job

Each completed job writes these values to `report.json`:

```text
seconds_total       time for the whole job
seconds_inference   time spent in SAM 3
device              the hardware that ran SAM 3
images              number of images in the dataset
objects             number of objects in the dataset
```

Use them to measure your own inputs. See [Methodology](/docs/methodology).

## Published SAM 3 results

SAM 3 is the model Spyglass runs. Meta publishes its results on the SA-Co/Gold benchmark in the [SAM 3 README](https://github.com/facebookresearch/sam3#sa-co-dataset). The metric is mask cgF1. These numbers are Meta's, not Spyglass's.

| Model | mask cgF1 |
|---|---|
| Human | 72.8 |
| SAM 3 | 54.1 |
| OWLv2* | 24.6 |
| DINO-X | 21.3 |
| Gemini 2.5 | 13.0 |
| Spyglass | Not scored on SA-Co/Gold (COCO sample above) |

The source marks OWLv2 with an asterisk. Read the SAM 3 README for the meaning and the conditions of each row.

## Before you cite a result

- A Spyglass number needs a run with a stated input, object list, format, frame count and hardware.
- A result from one run is one observation. Repeat the run before you report it.
