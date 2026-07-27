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
    gold = parser.add_mutually_exclusive_group(required=True)
    gold.add_argument("--gold-dir", type=Path)
    gold.add_argument(
        "--gold-reference",
        type=Path,
        help="기존 final result의 prediction rows에서 opaque ID별 gold를 재사용",
    )
    parser.add_argument("--candidate-slug", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    rows = []
    batches = []
    candidate = None
    if args.gold_dir:
        fold_sources = [
            (
                gold_path.name.removesuffix(".gold.json"),
                json.loads(gold_path.read_text(encoding="utf-8")),
            )
            for gold_path in sorted(args.gold_dir.glob("*.gold.json"))
        ]
    else:
        reference = json.loads(args.gold_reference.read_text(encoding="utf-8"))
        reference_rows = reference.get("predictions", [])
        by_speaker: dict[str, list[dict]] = {}
        for row in reference_rows:
            by_speaker.setdefault(str(row["speaker"]), []).append(row)
        fold_sources = [
            (
                speaker,
                {
                    "items": [{"id": row["id"]} for row in speaker_rows],
                    "gold": {
                        row["id"]: {"label": row["gold"], "speaker": speaker}
                        for row in speaker_rows
                    },
                },
            )
            for speaker, speaker_rows in sorted(by_speaker.items())
        ]

    expected_ids: set[str] = set()
    for speaker, gold_manifest in fold_sources:
        pred_path = args.pred_dir / speaker / f"{args.candidate_slug}.json"
        artifact = json.loads(pred_path.read_text(encoding="utf-8"))
        if (
            args.gold_dir
            and artifact["item_set_sha256"] != gold_manifest["item_set_sha256"]
        ):
            raise ValueError(f"{speaker}: item-set digest mismatch")
        candidate = artifact["candidate"]
        prediction_rows = [
            row for batch in artifact["batches"] for row in batch["predictions"]
        ]
        prediction_ids = [row["id"] for row in prediction_rows]
        fold_expected_ids = {item["id"] for item in gold_manifest["items"]}
        if len(prediction_ids) != len(set(prediction_ids)):
            raise ValueError(f"{speaker}: prediction ID 중복")
        if set(prediction_ids) != fold_expected_ids:
            raise ValueError(f"{speaker}: reference gold와 prediction ID가 다릅니다")
        by_id = {
            row["id"]: row.get("label")
            for row in prediction_rows
        }
        for item in gold_manifest["items"]:
            item_id = item["id"]
            expected_ids.add(item_id)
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
    if set(ids) != expected_ids:
        raise ValueError("reference gold와 prediction ID가 다릅니다")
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
