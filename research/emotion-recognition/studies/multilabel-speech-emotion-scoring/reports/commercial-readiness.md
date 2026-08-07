# Commercial readiness

**Status: `commercial-evaluation-blocked`; no exportable model exists.**

| gate | result | evidence |
|---|---|---|
| License/provenance | fail | AI-Hub 263 is retained as research-restricted because the verified standard policy does not explicitly establish commercial evaluation rights. Export code rejects restricted ancestors. |
| Metric | fail | Acoustic and frozen WavLM-conv validation Brier are worse than prevalence in all folds and not all seven non-degenerate precision-constrained thresholds are feasible. |
| Locked test | fail | Intentionally not accessed (`test_access_count=0`) because validation did not yield an eligible frozen candidate. |
| Commercial human evaluation | fail | No commercially evaluable seven-emotion Korean human-speech test set with the planned independent four-person panel is present. |
| Privacy/retention implementation | pass (prototype) | Owner-scoped encrypted storage, 30-day TTL purge, explicit deletion, invalid-upload rejection, and orphan cleanup are tested. No external beta was run. |
| API request-path smoke | pass (fixture only) | No request errors were observed in 3 x 100 one-minute and 3 x 20 five-minute requests at concurrency 5. The five-minute sample is too small to estimate p95 or an error rate. This is not production-model latency evidence. |
| Container/export digest | not produced | Packaging an unapproved model would create a misleading release artifact. |

The technical prerequisites for export include an independently licensed commercial
evaluation, frozen thresholds, one locked-test access, production-model load testing,
and a provenance digest. The verified AI-Hub policy permits commercial R&D/model
training but does not establish commercial evaluation rights or redistribution; the
current conservative code therefore blocks a 263-derived export until that lineage
interpretation is resolved. A legal/privacy review of identifiable speech processing
and retention is outside this study and has not been performed. The enforcement logic
does not waive any missing prerequisite.
