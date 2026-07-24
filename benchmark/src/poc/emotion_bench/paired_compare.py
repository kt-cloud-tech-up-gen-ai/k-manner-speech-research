"""같은 item의 두 prediction을 speaker-cluster bootstrap으로 비교한다."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from poc.emotion_bench.dataset import LABELS


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--a", type=Path, required=True)
    parser.add_argument("--b", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--n-boot", type=int, default=10000)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    a = json.loads(args.a.read_text(encoding="utf-8"))
    b = json.loads(args.b.read_text(encoding="utf-8"))
    rows_a = {row["id"]: row for row in a["predictions"]}
    rows_b = {row["id"]: row for row in b["predictions"]}
    if set(rows_a) != set(rows_b):
        raise ValueError("paired item ID가 다릅니다")
    ids = sorted(rows_a)
    speakers = sorted({rows_a[item_id]["speaker"] for item_id in ids})
    label_index = {label: idx for idx, label in enumerate(LABELS)}
    invalid_index = len(LABELS)
    speaker_index = {speaker: idx for idx, speaker in enumerate(speakers)}
    counts_a = np.zeros((len(speakers), len(LABELS), len(LABELS) + 1), dtype=np.int64)
    counts_b = np.zeros_like(counts_a)
    for item_id in ids:
        speaker_idx = speaker_index[rows_a[item_id]["speaker"]]
        gold_idx = label_index[rows_a[item_id]["gold"]]
        pred_a_idx = label_index.get(rows_a[item_id]["pred"], invalid_index)
        pred_b_idx = label_index.get(rows_b[item_id]["pred"], invalid_index)
        counts_a[speaker_idx, gold_idx, pred_a_idx] += 1
        counts_b[speaker_idx, gold_idx, pred_b_idx] += 1

    def metrics_from_counts(counts: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """(…, gold, pred)의 confusion count를 accuracy/macro-F1로 변환한다."""
        known = counts[..., : len(LABELS)]
        true_positive = np.diagonal(known, axis1=-2, axis2=-1)
        false_positive = known.sum(axis=-2) - true_positive
        false_negative = counts.sum(axis=-1) - true_positive
        denominator = 2 * true_positive + false_positive + false_negative
        per_class_f1 = np.divide(
            2 * true_positive,
            denominator,
            out=np.zeros_like(true_positive, dtype=float),
            where=denominator != 0,
        )
        accuracy = true_positive.sum(axis=-1) / counts.sum(axis=(-2, -1))
        return accuracy, per_class_f1.mean(axis=-1)

    point_acc_a, point_f1_a = metrics_from_counts(counts_a.sum(axis=0))
    point_acc_b, point_f1_b = metrics_from_counts(counts_b.sum(axis=0))
    point = (point_acc_a, point_f1_a, point_acc_b, point_f1_b)
    rng = np.random.default_rng(args.seed)
    sampled = rng.integers(0, len(speakers), size=(args.n_boot, len(speakers)))
    boot_acc_a, boot_f1_a = metrics_from_counts(counts_a[sampled].sum(axis=1))
    boot_acc_b, boot_f1_b = metrics_from_counts(counts_b[sampled].sum(axis=1))
    arr = np.column_stack((boot_acc_b - boot_acc_a, boot_f1_b - boot_f1_a))
    result = {
        "a": a["candidate"],
        "b": b["candidate"],
        "n_items": len(ids),
        "n_speakers": len(speakers),
        "point": {
            "accuracy_a": round(float(point[0]), 6),
            "macro_f1_a": round(float(point[1]), 6),
            "accuracy_b": round(float(point[2]), 6),
            "macro_f1_b": round(float(point[3]), 6),
            "delta_accuracy_b_minus_a": round(float(point[2] - point[0]), 6),
            "delta_macro_f1_b_minus_a": round(float(point[3] - point[1]), 6),
        },
        "delta_accuracy_95ci": [
            round(float(value), 6) for value in np.percentile(arr[:, 0], [2.5, 97.5])
        ],
        "delta_macro_f1_95ci": [
            round(float(value), 6) for value in np.percentile(arr[:, 1], [2.5, 97.5])
        ],
    }
    args.out.write_text(
        json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
