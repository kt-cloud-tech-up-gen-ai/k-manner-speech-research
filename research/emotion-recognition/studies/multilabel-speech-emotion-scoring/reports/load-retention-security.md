# Load, retention, and security report

The API path validates a maximum 50 MB / five-minute upload, decodes the whole file,
covers it with at most 30-second windows, aggregates every window, then stores the raw
payload under an owner-scoped encrypted record. Deletes reject an owner mismatch;
expired, corrupt, and orphan records are purged.

The infrastructure load fixture ran three repetitions at concurrency 5:

- 100 one-minute requests per repetition: no observed request errors; observed p95
  0.0424–0.0557 seconds.
- 20 five-minute requests per repetition: no observed request errors; observed p95
  0.1744–0.2398 seconds.

These timings cover FastAPI, audio decode/windowing, a deterministic fixture model, and
encrypted storage. They explicitly exclude a production speech encoder and network
deployment. In particular, 20 samples are insufficient for a reliable p95 estimate and
the run cannot establish an availability/error rate. It is a request-path smoke test,
not a latency gate. Results are in
[`infrastructure-load-test.json`](../artifacts/results/infrastructure-load-test.json).
