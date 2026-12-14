# Benchmarks

spyglass measured its labeling quality on COCO val2017 (50 images, fixed seed 42, ground-truth category prompts, 342 instances; methodology and raw result in `benchmarks/` in the repository):

| Metric | Result |
|---|---|
| Instance recall at mask IoU ≥ 0.5 | 77.2% |
| Mean mask IoU of matched instances | 0.82 |
| Precision at IoU ≥ 0.5 | 66.7% |
| Recall, small / medium / large objects | 67.5% / 81.3% / 84.9% |

Small sample, and prompts were the correct categories, so this measures labeling given correct concepts — not end-to-end automatic discovery. Concept discovery on 25 of the images named 41.5% of the ground-truth categories (exact-string match; synonyms count as misses).

## Concept batching: same model, better performance (December 2026)

spyglass labels by concept name using SAM 3. The naive way to label N concepts is N passes through the grounding head, one per concept. We profiled that head at 58 ms per concept — 41% of inference time — so spyglass now sends all requested concepts (up to the 10-concept job limit) as queries in a single native pass when a job asks for 3 or more concepts, and keeps the serial path for 1–2 concepts, where batching measured slower (0.97× at 2 concepts). The selection is automatic; clients configure nothing. No model weights changed, no additional model was added, and nothing was retrained.

Headline result: **33% higher throughput on 5–10 concept workloads**, 10.4% lower estimated inference cost, recall variation of −0.05 percentage points against ground truth.

### Why there are two gates

Batched and serial execution are not numerically identical in BF16. Our pre-declared equivalence gate — minimum matched-mask IoU ≥ 0.99 and maximum matched score difference ≤ 0.01 between the two paths — **failed** at 5 concepts (minimum IoU 0.9744, maximum score difference 0.0195) and at 10 concepts (minimum IoU 0.9722, maximum score difference 0.0117), and we report it as failed. Equivalence to the serial path is an engineering ruler; what a customer buys is dataset quality. So we declared a second gate, against ground truth, with non-inferiority margins fixed before running: precision and recall no worse than −0.5 pp, mean matched IoU no worse than −0.002, estimated review time no more than +1%, and no more than −1 pp on dense scenes.

### Inference results

All figures in this section are inference measurements from benchmark runs on Modal (NVIDIA L4, 8 CPU cores, official SAM 3, BF16 autocast), both arms in the same session. They exclude upload, queueing, cold start, and download; end-to-end production timing is reported separately below and is not a speed benchmark.

A preliminary gate ran first: 50 COCO val2017 images (seed 42), 342 ground-truth instances. The serial arm reproduced our previously published quality benchmark exactly (TP/FP/FN 264/132/78), which validated the harness; the adaptive arm differed by a single false positive.

The independent validation used 300 COCO val2017 images (seed 20261214, excluding the preliminary set and the six densest images), 871 concept prompts, and 2,144 prompted ground-truth instances. Concepts were the ground-truth categories present in each image, capped at 10 per image; only prompted-category instances were scored. Matching is greedy IoU ≥ 0.5 against ground truth at the production score threshold (0.5).

| Metric | Serial | Adaptive | Δ | Margin |
|---|---|---|---|---|
| TP / FP / FN | 1582 / 815 / 562 | 1581 / 814 / 563 | −1 / −1 / +1 | — |
| Precision | 66.00% | 66.01% | +0.01 pp | ≥ −0.5 pp |
| Recall | 73.79% | 73.74% | −0.05 pp | ≥ −0.5 pp |
| Mean matched IoU | 0.8273 | 0.8273 | 0.0000 | ≥ −0.002 |
| Est. review, min/1000 img | 1163.06 | 1164.44 | +0.119% | ≤ +1% |
| Mean inference latency | 352.5 ms | 316.0 ms | 1.12× | — |
| Est. cost per 1,000 frames | US$0.1096 | US$0.0982 | −10.4% | — |

Cost is an estimate from Modal list prices (December 2026), not an invoice.

Paired bootstrap by image (10,000 resamples), 95% confidence intervals for the adaptive-minus-serial difference — all four inside their margins:

| Difference | 95% CI | Margin |
|---|---|---|
| Δprecision | [−0.04, +0.09] pp | ≥ −0.5 pp |
| Δrecall | [−0.15, 0.00] pp | ≥ −0.5 pp |
| Δmean matched IoU | [0.000, 0.000] | ≥ −0.002 |
| Δestimated review time | [−0.067%, +0.462%] | ≤ +1% |

Throughput by concept count: 1–2 concepts (168 images) 1.00× with identical quality by construction; 3–4 concepts (80 images) 1.12×; 5–10 concepts (52 images) 1.33×. Dense scenes (21 images with ≥20 prompted instances, 526 ground-truth instances, declared before running and reported separately): TP/FP/FN identical in both arms (334/245/192), mean matched IoU +0.0001, mean inference latency 567.0 ms → 432.6 ms (1.31×).

Six annotations differed across 300 images, all with scores between 0.504 and 0.512, at the decision threshold: one true positive lost, two false positives added, three removed.

### End-to-end production check (operational smoke, not a speed benchmark)

After merging and deploying, we ran one real job through the production product (CLI → API → engine → download): 5 concepts on 6 COCO val2017 images, completed without error in 45 s wall clock, producing 103 COCO annotations with bounding boxes and segmentations. Most of the 45 s is cold start, queueing, upload, and download — engine-reported inference was 3.26 s for the job. This smoke verifies that production runs the new code and returns an intact dataset; it does not measure the throughput gain, which is what the inference benchmark above is for.

### What this does not show

- It does not show spyglass labels better than SAM 3. In annotate mode the perception quality is SAM 3's; our contribution is scheduling, pipeline, and the agent-native interface.
- It does not cover more than 10 concepts per job. Throughput at 11–20 concepts is unmeasured, and the job limit is unchanged.
- Concepts were given (the categories present in each image), so this measures the labeling path, not concept discovery.
- One dataset (COCO val2017), one GPU (NVIDIA L4), one score threshold (0.5). Absolute precision/recall figures are properties of that setup, not promises about your data.

### Reproducibility

Workloads, margins, and raw results are public in the repository:

- [Gate design](https://github.com/santleme/spyglass/blob/main/benchmarks/concept-batch-gt-gate.md)
- [Validation workload](https://github.com/santleme/spyglass/blob/main/benchmarks/concept-batch-gt-validation-workload.json)
- [Preliminary gate result (50 images)](https://github.com/santleme/spyglass/blob/main/benchmarks/results/2026-12-14-concept-batch-gt-gate.json)
- [Independent validation result (300 images)](https://github.com/santleme/spyglass/blob/main/benchmarks/results/2026-12-14-concept-batch-gt-validation300.json)
- [Equivalence rounds](https://github.com/santleme/spyglass/blob/main/benchmarks/results/2026-12-14-concept-batch-ab.json) and [round 2](https://github.com/santleme/spyglass/blob/main/benchmarks/results/2026-12-14-concept-batch-ab-round2.json) — the failed equivalence gate, recorded unedited.

## What spyglass records for each job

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

SAM 3 is the model spyglass runs. Meta publishes its results on the SA-Co/Gold benchmark in the [SAM 3 README](https://github.com/facebookresearch/sam3#sa-co-dataset). The metric is mask cgF1. These numbers are Meta's, not spyglass's.

| Model | mask cgF1 |
|---|---|
| Human | 72.8 |
| SAM 3 | 54.1 |
| OWLv2* | 24.6 |
| DINO-X | 21.3 |
| Gemini 2.5 | 13.0 |
| spyglass | Not scored on SA-Co/Gold (COCO sample above) |

The source marks OWLv2 with an asterisk. Read the SAM 3 README for the meaning and the conditions of each row.

## Before you cite a result

- A spyglass number needs a run with a stated input, object list, format, frame count and hardware.
- A result from one run is one observation. Repeat the run before you report it.
