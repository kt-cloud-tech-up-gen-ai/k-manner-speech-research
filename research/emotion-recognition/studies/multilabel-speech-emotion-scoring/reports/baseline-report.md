# Validation baseline report

## Scope and decision

This report uses validation partitions only. `test_access_count=0`; no locked-test
prediction or label-support inspection was made. The same deterministic
release-holdout folds and metric code were used for all three pre-registered baseline
families. Folds use the unstratified valid pool, of which 15,069/43,974 (34.3%) are
flagged low quality. No clean-audio subgroup result is claimed.

| release | val n | prevalence Brier / mAP / F2 | acoustic Brier / mAP / F2 | frozen WavLM-conv Brier / mAP / F2 |
|---|---:|---:|---:|---:|
| release_4 | 5,666 | 0.0601 / 0.2141 / 0.0000 | 0.1929 / 0.2821 / 0.1590 | 0.1721 / 0.3857 / 0.2421 |
| release_5 | 6,249 | 0.0624 / 0.2167 / 0.0000 | 0.1955 / 0.2677 / 0.0913 | 0.1761 / 0.3690 / 0.2101 |
| release_5_2 | 5,029 | 0.0562 / 0.1928 / 0.0000 | 0.2082 / 0.2218 / 0.1188 | 0.1769 / 0.2882 / 0.1660 |

Frozen WavLM convolutional embeddings improve macro-mAP by 0.095–0.172 absolute over
the constant prevalence ranker and outperform the handcrafted acoustic baseline. They
still make class-macro Brier 2.8–3.1 times worse than prevalence and therefore fail the
pre-registered soft-score gate (`<= 0.95 x best baseline Brier`). No candidate produces
a non-degenerate precision-0.60-constrained threshold for every emotion in any fold.
No candidate is eligible for release or locked-test promotion.

## Conservative threshold amendment and results

An independent Opus audit found that the original precision-only rule counted operating
points with one to four predicted positives and an all-positive sadness rule as
feasible. The protocol and code now additionally require at least 50 predicted
positives and precision at least 0.01 above validation class prevalence. This is a
post-registration conservative amendment: it removes prior passes and cannot make a
candidate easier to approve.

- Acoustic: release_4 neutral/sadness; release_5 neutral/sadness; release_5_2 sadness.
  Every other emotion is infeasible.
- Frozen WavLM-conv: release_4 anger/happiness/neutral/sadness; release_5
  anger/neutral/sadness; release_5_2 anger/sadness. Disgust, fear, and surprise are
  infeasible in all folds.
- release_5_2 surprise has only 34 validation hard positives and is `underpowered`.

Even feasible WavLM anger/happiness points have low recall (0.038–0.201); feasibility
does not mean the pre-registered recall target is met. All formally feasible sadness
points are high-coverage: they predict positive for roughly 73–98% of validation
items. In release_5_2, frozen and acoustic precision clear the 0.01 lift floor by only
about 0.002 and 0.001 respectively. The amendment removed the exactly-all-positive
rule, not every near-degenerate rule; these are not usable operating points.

## Feature-extraction record and limits

The frozen candidate uses the fixed convolutional feature encoder and projection from
`microsoft/wavlm-base-plus`, mean-pooled to 768 dimensions, followed by the same
train-only standardized one-vs-rest logistic head. All 43,974 items were processed on
CPU in 16,456.9 seconds; the private 121 MiB cache digest is recorded publicly without
publishing embeddings.

No model was selected and no test, calibration, seed-variance, GPU memory, full
12-layer WavLM, or production-model latency claim is made. Machine-readable results are
in [`validation-baselines.json`](../artifacts/results/validation-baselines.json) and
[`frozen-feature-extraction.json`](../artifacts/results/frozen-feature-extraction.json).
