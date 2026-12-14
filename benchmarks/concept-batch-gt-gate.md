# Concept batching — ground-truth quality gate (design, not yet run)

Status: **designed 2026-12-14, awaiting Lucas's approval to run.**
Nothing here has been measured. The round-2 equivalence gate
(`gate2`: matched min mask IoU ≥ 0.99, matched max score diff ≤ 0.01,
unmatched ≤ 0.5%, flips ≤ 5/10k) **failed and stays recorded as
failed** — this second gate does not replace or relax it. It answers
the different question Lucas posed: equivalence to serial SAM 3 is
not equivalence of quality against the real object. Some divergences
may help, some may hurt; only ground truth says.

## Design

Paired comparison, same images, same prompts, same container:

- **Arms**: serial bf16 (production today) vs batched bf16; add
  batched selective-fp32 scoring as a third arm only if round 3
  reads "resolves" or "partial" (otherwise it is not a candidate).
- **Workload**: the quality benchmark's 50 COCO val2017 images
  (seed 42, 342 GT instances, GT category prompts per image — see
  `benchmarks/results/2026-12-13-quality.json`) plus the 6 densest
  val2017 images reported as a separate dense subset. Prompt count
  per image varies with GT categories present; record the
  distribution, because batching gain and divergence both grow with
  concept count. Images with < 3 prompts exercise the serial side of
  the adaptive strategy and should show no divergence by construction.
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
