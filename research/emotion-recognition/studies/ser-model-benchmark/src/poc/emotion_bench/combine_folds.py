"""8개 LOSO fold prediction을 중복 없이 합쳐 전체 지표를 계산한다."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from poc.emotion_bench.dataset import LABELS
from poc.emotion_bench.metrics import (
    classification_report,
    cluster_bootstrap_accuracy_f1,
    latency_report,
)
from poc.emotion_bench.score import _usage_summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pred-dir", type=Path, required=True)
    parser.add_argument("--gold-dir", type=Path, required=True)
    parser.add_argument("--candidate-slug", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    rows = []
    batches = []
    candidate = None
    for gold_path in sorted(args.gold_dir.glob("*.gold.json")):
        speaker = gold_path.name.removesuffix(".gold.json")
        pred_path = args.pred_dir / speaker / f"{args.candidate_slug}.json"
        artifact = json.loads(pred_path.read_text(encoding="utf-8"))
        gold_manifest = json.loads(gold_path.read_text(encoding="utf-8"))
        if artifact["item_set_sha256"] != gold_manifest["item_set_sha256"]:
            raise ValueError(f"{speaker}: item-set digest mismatch")
        candidate = artifact["candidate"]
        by_id = {
            row["id"]: row.get("label")
            for batch in artifact["batches"]
            for row in batch["predictions"]
        }
        for item in gold_manifest["items"]:
            item_id = item["id"]
            rows.append(
                {
                    "id": item_id,
                    "speaker": speaker,
                    "gold": gold_manifest["gold"][item_id]["label"],
                    "pred": by_id.get(item_id),
                }
            )
        batches.extend(artifact["batches"])
    ids = [row["id"] for row in rows]
    if len(ids) != len(set(ids)):
        raise ValueError("fold 간 prediction ID 중복")
    gold = [row["gold"] for row in rows]
    pred = [row["pred"] for row in rows]
    speakers = [row["speaker"] for row in rows]
    result = {
        "candidate": candidate,
        "n_folds": len(set(speakers)),
        "metrics": classification_report(gold, pred, LABELS),
        "bootstrap": cluster_bootstrap_accuracy_f1(
            gold, pred, speakers, LABELS, n_boot=2000, seed=42
        ),
        "latency_per_fold_request": latency_report(
            [batch["latency_sec"] for batch in batches]
        ),
        "latency_per_item_effective": latency_report(
            [
                batch["latency_sec_per_item_effective"]
                for batch in batches
                for _ in range(batch["n_items"])
            ]
        ),
        "usage": _usage_summary(batches),
        "predictions": rows,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                **candidate,
                **result["metrics"],
                "mean_fold_request_sec": result["latency_per_fold_request"]["mean_sec"],
                "reported_cost_usd": result["usage"]["reported_cost_usd"],
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
