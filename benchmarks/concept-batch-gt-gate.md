# Concept batching — ground-truth quality gate

Status: **approved by Lucas 2026-12-14, rigid cap US$ 0.04, preliminary
gate only** (50 images cannot prove non-inferiority at these margins;
a pass means validate on a larger independent sample before enabling
by default). Bench: `engine/bench_concept_batch_gt_modal.py`,
workload: `benchmarks/concept-batch-gt-workload.json`, scoring local:
`engine/bench_concept_batch_gt_score.py`. The round-2 equivalence gate
(`gate2`: matched min mask IoU ≥ 0.99, matched max score diff ≤ 0.01,
unmatched ≤ 0.5%, flips ≤ 5/10k) **failed and stays recorded as
failed** — this second gate does not replace or relax it. It answers
the different question Lucas posed: equivalence to serial SAM 3 is
not equivalence of quality against the real object. Some divergences
may help, some may hurt; only ground truth says.

## Design

Paired comparison, same images, same prompts, same container:

- **Arms**: serial bf16 (production today) vs adaptive batched bf16
  (serial below 3 concepts — batching loses at 2, round 1 — one
  batched pass at 3+). Round 3 read "no", so no selective-fp32 arm.
- **Workload**: the quality benchmark's 50 COCO val2017 images
  (seed 42, 342 GT instances, GT category prompts per image — see
  `benchmarks/results/2026-12-13-quality.json`) plus the 6 densest
  val2017 images reported as a separate dense subset. Prompt count
  per image varies with GT categories present (distribution recorded
  in the result), because batching gain and divergence both grow with
  concept count. Dense images present up to 13 categories; prompts
  cap at 10 (the API regime under test), chosen by GT instance count,
  and only GT instances of prompted categories are scored (320 of 324
  dense instances). Images with < 3 prompts exercise the serial side
  of the adaptive strategy and show no divergence by construction.
- **Matching**: greedy IoU ≥ 0.5 against GT, as the quality benchmark
  already does (`benchmarks/quality.py` methodology), per arm.
- **Metrics per arm**: precision, recall (IoU ≥ 0.5), mean IoU of
  matched pairs, false positives, missed instances; dense subset
  reported separately, never averaged away.
- **Review cost**: minutes per 1,000 images under the recorded
  review model (delete a false positive ≈ 5 s, add a missed
  instance ≈ 30 s — the asymmetry that made threshold-raising
  counterproductive in the quality study). Same model both arms;
  only the counts differ.
- **Latency**: mean ms/frame per arm on the same images, so the
  quality verdict travels with the speed it buys.

## Non-inferiority margins (declared before running)

Paired on identical images, so these are bounds on the paired
difference (batched − serial), not on either arm's absolute quality:

| Metric | Margin |
|---|---|
| Precision vs GT | Δ ≥ −0.5 pp |
| Recall vs GT | Δ ≥ −0.5 pp |
| Mean matched IoU vs GT | Δ ≥ −0.002 |
| Review minutes / 1,000 images | Δ ≤ +1% |
| Dense subset recall | Δ ≥ −1.0 pp |
| Dense subset precision | Δ ≥ −1.0 pp |

Honesty about resolution: 342 GT instances means 0.5 pp of recall is
~1.7 instances. The paired design makes the *difference* exact for
this sample (same images, deterministic arms), but generalising past
the sample needs the uncertainty stated: report the exact paired
diffs plus a per-image bootstrap interval, and read a pass as "no
degradation visible at this sample size", not proof of equality.
If a margin lands within noise of the boundary, the honest move is a
larger sample, not a moved margin.

## Cost estimate (to approve before running)

Serial annotate on this pool measured 0.663 s/image (quality
benchmark); batched at these prompt counts ~0.45 s/image estimated
from round 1/2 speedups. Two arms over 56 images ≈ 62 s compute +
load ~21 s + fetch ~5 s (annotations zip needed for GT) + 30 s
scaledown ≈ 118 billed seconds ≈ **US$ 0.037** at the recorded
Dec 2026 Modal list rates. A third selective-fp32 arm adds ~25 s
≈ US$ 0.045 total. Estimate, not invoice; memory not included.

## What a pass would and would not justify

A pass justifies enabling the adaptive strategy (serial 1–2
concepts, batched ≥ 3) on quality grounds *despite* gate2's failure,
with both results recorded side by side. It does not justify
raising the 10-concept API cap: 11–20 concepts is a different
regime (speed, VRAM, equivalence and GT quality all unmeasured
there) and a pricing decision, since credits are per image.

## Result (2026-12-14, preliminary gate PASSED)

One L4 session, US$ 0.0306 estimated (98.4 billed seconds: load
20.47 + fetch 1.63 + compute 46.26 + 30 scaledown) inside the rigid
US$ 0.04 cap. Full record:
`results/2026-12-14-concept-batch-gt-gate.json`.

Sample 50 (342 GT): serial TP/FP/FN 264/132/78 — exactly the
2026-12-13 quality benchmark, which validates the harness — vs
adaptive batched 264/133/78. Precision 0.6667 -> 0.6650 (-0.17 pp),
recall identical 0.7719, mean matched IoU identical 0.8235, review
minutes +0.167%. The single divergence: one added FP (image 76547,
dining table, score 0.5039, 10 concepts). Mean latency 386.2 ->
320.9 ms/frame on this workload.

Dense 6 (320 prompted GT), separate: serial 204/306/116 vs batched
205/305/115 — precision +0.20 pp, recall +0.31 pp, mean IoU +0.0002,
review -0.699%, latency 757.2 -> 511.7 ms/frame. Divergences: one
recall gained (31296 chair, IoU 0.8695, score 0.5039), one FP removed
(303566 apple, serial score 0.5078).

Every pre-declared margin passed. Honesty: the paired per-image
bootstrap 95% CI for precision delta is [-0.6, 0.0] pp, which crosses
the -0.5 pp margin — this is a point pass at this sample size, not
statistical proof of non-inferiority. Per Lucas's decision table
(quality preserved on the initial set -> validate on a larger
sample), the next step is a larger independent validation before
enabling the adaptive strategy by default. The equivalence gate2
stays failed and recorded as failed; default stays off; the
10-concept API cap does not move on this result.

## Independent validation, 300 images (approved 2026-12-14, rigid cap US$ 0.10)

Lucas approved after the preliminary pass, with the caveat recorded:
300 images raise statistical confidence but do not guarantee the
confidence interval lands inside the margin — that depends on the
errors found. Design declared before running:

- **Sample**: 300 COCO val2017 images, `random.Random(20261214)`
  over eligible images (≥1 non-crowd polygon instance), excluding
  the preliminary 50 (seed 42) and the 6 densest images. Workload:
  `benchmarks/concept-batch-gt-validation-workload.json` (871 prompts,
  2,144 prompted GT instances; concept-count distribution recorded
  in the result).
- **Dense subset**: inside the 300, images with ≥ 20 prompted GT
  instances (21 images, 526 GT), declared before running, reported
  separately against the dense margins.
- **Arms and margins**: identical to the preliminary gate — serial
  bf16 vs adaptive batched bf16 (serial <3 concepts, batched ≥3),
  prompts capped at 10, same non-inferiority margins (precision and
  recall Δ ≥ −0.5 pp, mean IoU Δ ≥ −0.002, review ≤ +1%, dense
  Δ ≥ −1 pp), paired per-image bootstrap, per-concept-count-band
  latency/quality, cost per 1,000 frames. The equivalence gate2
  stays failed and recorded as failed.
- **Budget**: rigid US$ 0.10 ≈ 321 billed seconds at the recorded
  rate. Estimate: load ~21 s + fetch of 300 jpgs (32-way parallel)
  ~15 s + two arms (serial profile estimate 111 s, batched arm
  conservatively also 111 s in the abort guard; measured adaptive
  gain makes ~200 s compute likelier) + 30 s scaledown ≈ 270–290
  billed seconds ≈ US$ 0.084–0.090. The in-session abort guard uses
  the conservative planned compute; a failure mid-run is recorded,
  never re-run.
- **Decision rule (Lucas)**: if non-inferiority confirms inside the
  margins, prepare adaptive-by-default activation in PR #38
  (automatic serial 1–2 / batched ≥3, env kill switch) and close
  this research front; merge/deploy stay his. Dense-concentrated
  degradation sends us to FP32-head investigation; significant
  degradation keeps serial. No FP32 head, no cap/threshold/margin
  changes in this round.

## Result (2026-12-14, independent 300-image validation PASSED)

One L4 session, US$ 0.0803 estimated (258.2 billed seconds: load
21.29 + fetch 1.78 + compute 205.18 + 30 scaledown) inside the rigid
US$ 0.10 cap. Full record:
`results/2026-12-14-concept-batch-gt-validation300.json`.

Validation 300 (2,144 prompted GT): serial TP/FP/FN 1582/815/562 vs
adaptive batched 1581/814/563. Precision +0.01 pp, recall -0.05 pp,
mean matched IoU 0.0000, review minutes +0.119% — every margin
passed, and this time the paired per-image bootstrap 95% CIs sit
inside the margins (precision [-0.04, +0.09] pp, recall
[-0.15, 0.00] pp, review [-0.067, +0.462]%). Mean latency
352.5 -> 316.0 ms/frame (1.12x on this concept mix; by band:
1-2 concepts 1.00x, 3-4 1.12x, 5-10 1.33x). Cost per 1,000 frames
US$ 0.1096 -> 0.0982 estimated. Six divergences total, all scores
near threshold; net effect -1 TP, -1 FP.

Dense subset (21 images, 526 GT), separate: identical TP/FP/FN
334/245/192 both arms, mean IoU +0.0001, latency 567.0 -> 432.6
ms/frame (1.31x). No dense-concentrated degradation.

Per Lucas's decision rule, adaptive-by-default activation is prepared
in PR #38: serial 1-2 concepts, batched >=3 automatically,
`SPYGLASS_CONCEPT_BATCH=0` kill switch, `=1` forces batched,
`SPYGLASS_CONCEPT_BATCH_SIZE` caps a pass. Merge and deploy stay
Lucas's call; preparing is not merging. The equivalence gate2 stays
failed and recorded as failed — this validation judges GT quality,
not numeric identity, and an implementation error is still not
definitively excluded (FP32 head never ran). The 10-concept API cap
does not move. This closes the concept-batching research front;
11-20 concepts remains unmeasured and a pricing decision.
