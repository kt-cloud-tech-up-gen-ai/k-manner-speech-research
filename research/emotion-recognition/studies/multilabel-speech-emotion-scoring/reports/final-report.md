# Final research report

## Outcome

**`research-complete/model-not-approved`**

The work reached the plan's valid non-release terminal state. A reproducible data,
evaluation, inference, API, retention, and provenance foundation was completed against
the locally available inputs. No model is released because the measured validation
gate fails, while license eligibility and independent commercial-evaluation gates are
unmet.

## Evidence produced

- 43,974 AI-Hub 263 items validated; 16 unavailable metadata rows quarantined. Of the
  valid pool, 15,069 (34.3%) are flagged low quality and 2 for review; baselines use the
  unstratified pool, so no clean-audio subgroup result is claimed.
- True five-rater soft targets and separate hard/ambiguous masks, seven fixed labels,
  raw agreement, and Gwet AC1 computed without publishing row-level labels.
- Three deterministic release-held-out folds, with normalized-transcript overlap
  removed and digests fixed. Reserved research test counts are 14,590 / 10,011 /
  19,373; 1,442 / 2,027 / 266 transcript overlaps are excluded. Test labels and
  predictions remain untouched; this is distinct from the absent commercial test set.
- All 43,974 audio files checksum-bound and converted to an eight-feature cache and a
  768-dimensional frozen WavLM-convolutional cache. The full frozen extraction ran for
  16,456.9 seconds on CPU; both row-level caches remain private.
- All three pre-registered baseline families were evaluated on validation only. Frozen
  WavLM-conv raised macro-mAP by 0.095–0.172 over prevalence but worsened Brier from
  0.0562–0.0624 to 0.1721–0.1769. It lacked all-seven-emotion thresholds in every fold.
- Full-file decode/window/aggregation, seven score and decision outputs, deterministic
  timeline deferral, encrypted owner-scoped TTL storage, explicit delete, restricted
  provenance rejection, and API error contracts implemented and tested.
- No request errors were observed in both fixture-model load profiles across three
  repetitions each. Sample size is insufficient for a tail-latency or availability
  claim, and this is not presented as production-model latency.
- Official-source research matrix fixes the dataset, model, TTS, license, disk, and
  temporal-label decisions and evidence digests.

## Task closure

| task | closure |
|---|---|
| T0–T3 | completed: environment, official matrix, label contract, private/public lineage and splits |
| T4 | completed: prevalence, acoustic logistic, and frozen WavLM-conv + sigmoid baselines measured on all three validation folds |
| T5 | blocked input recorded: no Google credentials/spend authorization, generated TTS panel, or new four-human annotations |
| T6–T7 | validation gate failed; no eligible candidate, so calibration freeze and locked test were correctly not executed |
| T8 | deferred: `timeline_status=deferred`; timed-label eligibility was not established |
| T9 | completed as a model-agnostic full-file inference pipeline |
| T10 | prototype API, retention, deletion, and fixture load completed; production model/container gate not claimed |
| T11 | commercial export blocked by provenance and missing commercial evaluation |
| T12 | completed: failures, reproducibility, tests, costs, and final gate status documented |

## Why stopping is correct

The pre-registered rules forbid lowering the precision threshold, using synthetic data
to fill test support, inspecting test to select a candidate, or calling research-only
evaluation commercial. Continuing to a locked test or deployable image would consume
the one-time test boundary and manufacture a release artifact after validation already
failed. The next authorized run needs new external inputs: a stronger trainable or
full-depth encoder run, independent four-rater labels, and commercially evaluable
Korean human speech.

## Reproduction and verification

```bash
env UV_CACHE_DIR=/private/tmp/k-manner-uv-cache uv sync --locked
env UV_CACHE_DIR=/private/tmp/k-manner-uv-cache uv run pytest -q
env UV_CACHE_DIR=/private/tmp/k-manner-uv-cache uv run python -m k_manner_emotion.loadtest \
  --out artifacts/results/infrastructure-load-test.json
```

Private row-level gold, folds, feature caches, audio, and model weights are ignored by
Git. Public results contain only aggregates and immutable digests.
