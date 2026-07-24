"""CLI prediction artifact를 private gold와 결합해 점수화한다."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from poc.emotion_bench.dataset import LABELS
from poc.emotion_bench.metrics import (
    classification_report,
    cluster_bootstrap_accuracy_f1,
    latency_report,
)


def _usage_summary(batches: list[dict[str, Any]]) -> dict[str, Any]:
    total_cost_usd = 0.0
    input_tokens = 0
    cached_input_tokens = 0
    output_tokens = 0
    reasoning_output_tokens = 0
    canonical_models: set[str] = set()
    for batch in batches:
        telemetry = batch.get("telemetry", {})
        total_cost_usd += float(telemetry.get("total_cost_usd", 0.0) or 0.0)
        for details in telemetry.get("modelUsage", {}).values():
            canonical = details.get("canonicalModel")
            if canonical:
                canonical_models.add(str(canonical))
        for event in telemetry.get("events", []):
            if event.get("type") != "turn.completed":
                continue
            usage = event.get("usage", {})
            input_tokens += int(usage.get("input_tokens", 0) or 0)
            cached_input_tokens += int(usage.get("cached_input_tokens", 0) or 0)
            output_tokens += int(usage.get("output_tokens", 0) or 0)
            reasoning_output_tokens += int(usage.get("reasoning_output_tokens", 0) or 0)
    return {
        "reported_cost_usd": round(total_cost_usd, 6),
        "input_tokens": input_tokens,
        "cached_input_tokens": cached_input_tokens,
        "output_tokens": output_tokens,
        "reasoning_output_tokens": reasoning_output_tokens,
        "canonical_models": sorted(canonical_models),
    }


def score_artifact(
    prediction_path: Path,
    gold_path: Path,
    *,
    n_boot: int = 2000,
) -> dict[str, Any]:
    artifact = json.loads(prediction_path.read_text(encoding="utf-8"))
    gold_manifest = json.loads(gold_path.read_text(encoding="utf-8"))
    if artifact["item_set_sha256"] != gold_manifest["item_set_sha256"]:
        raise ValueError("prediction과 gold의 item-set digest가 다릅니다")
    predictions: dict[str, str | None] = {}
    batch_latencies = []
    effective_latencies = []
    first_attempt_failures = 0
    final_failures = 0
    for batch in artifact["batches"]:
        batch_latencies.append(float(batch["latency_sec"]))
        effective_latencies.extend(
            [float(batch["latency_sec_per_item_effective"])] * int(batch["n_items"])
        )
        first_attempt_failures += int(not batch["first_attempt_ok"])
        final_failures += int(not batch["final_ok"])
        for row in batch["predictions"]:
            item_id = str(row["id"])
            if item_id in predictions:
                raise ValueError(f"중복 prediction ID: {item_id}")
            predictions[item_id] = row.get("label")

    ordered_ids = [item["id"] for item in gold_manifest["items"]]
    gold = [gold_manifest["gold"][item_id]["label"] for item_id in ordered_ids]
    pred = [predictions.get(item_id) for item_id in ordered_ids]
    speakers = [gold_manifest["gold"][item_id]["speaker"] for item_id in ordered_ids]
    return {
        "candidate": artifact["candidate"],
        "item_set_sha256": artifact["item_set_sha256"],
        "metrics": classification_report(gold, pred, LABELS),
        "bootstrap": cluster_bootstrap_accuracy_f1(
            gold, pred, speakers, LABELS, n_boot=n_boot, seed=42
        ),
        "latency_per_request": latency_report(batch_latencies),
        "latency_per_item_effective": latency_report(effective_latencies),
        "reliability": {
            "n_batches": len(artifact["batches"]),
            "first_attempt_failure_batches": first_attempt_failures,
            "final_failure_batches": final_failures,
        },
        "usage": _usage_summary(artifact["batches"]),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--gold", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--n-boot", type=int, default=2000)
    args = parser.parse_args()
    result = score_artifact(args.predictions, args.gold, n_boot=args.n_boot)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                **result["candidate"],
                **result["metrics"],
                "mean_request_sec": result["latency_per_request"]["mean_sec"],
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
