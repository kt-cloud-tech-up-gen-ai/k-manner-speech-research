# Failure analysis and follow-up queue

This analysis is deliberately limited to validation results and the verified data
contract. There is no locked-test error set because no candidate cleared validation.

1. **Rare-emotion false negatives.** Disgust, fear, and surprise repeatedly lack a
   feasible precision-constrained threshold or have near-zero recall. Next experiment:
   frozen speech embeddings with train-only class-balanced loss; do not lower the
   precision floor.
2. **False positives and score calibration.** The acoustic model raises mAP but makes
   Brier much worse in every fold, indicating poorly calibrated, over-dispersed soft
   scores. Next experiment: validation-only temperature, Platt, and isotonic comparison
   after a stronger encoder is trained.
3. **Annotator disagreement.** Sadness has the lowest Gwet AC1 (0.554) and neutral the
   next-lowest (0.705). Ambiguous one-vote cells remain in Brier evaluation but are
   masked for hard AP/F2, so disagreement is not silently converted to a hard label.
4. **Recording quality.** Of 43,974 valid items, 15,069 are low-quality and 2 require
   review. Noise, clipping, and low volume need separate validation slices before any
   release claim.
5. **Long-file aggregation.** Full-duration coverage and duration-weighted aggregation
   are tested, but no eligible temporal-label dataset was verified. Timeline output is
   therefore deterministically deferred, and mean/max/noisy-or selection remains a
   validation experiment rather than a test-time choice.

The queue above is a future research program, not evidence that the current model will
pass. Synthetic audio may be train-only and cannot repair test support.

