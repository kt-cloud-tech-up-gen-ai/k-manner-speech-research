"""음향 요약만 쓰는 누수 방지 LOSO 진단 baseline."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from poc.emotion_bench.dataset import FEATURE_KEYS, LABELS, load_hikia
from poc.emotion_bench.metrics import (
    classification_report,
    cluster_bootstrap_accuracy_f1,
    latency_report,
)


def run_loso(root: Path, *, c_value: float, seed: int) -> dict:
    items = load_hikia(root)
    speakers = sorted({item.speaker for item in items})
    predictions: dict[str, str] = {}
    latencies: list[float] = []
    for held_out in speakers:
        train = [item for item in items if item.speaker != held_out]
        test = [item for item in items if item.speaker == held_out]
        x_train = np.asarray(
            [
                [item.features[key] for key in FEATURE_KEYS]
                + [item.speaker_z[key] for key in FEATURE_KEYS]
                for item in train
            ],
            dtype=float,
        )
        x_test = np.asarray(
            [
                [item.features[key] for key in FEATURE_KEYS]
                + [item.speaker_z[key] for key in FEATURE_KEYS]
                for item in test
            ],
            dtype=float,
        )
        model = make_pipeline(
            StandardScaler(),
            LogisticRegression(
                C=c_value,
                class_weight="balanced",
                max_iter=3000,
                random_state=seed,
            ),
        )
        model.fit(x_train, [item.label for item in train])
        started = time.perf_counter()
        fold_pred = model.predict(x_test)
        elapsed = time.perf_counter() - started
        latencies.extend([elapsed / len(test)] * len(test))
        predictions.update(
            {item.opaque_id: str(pred) for item, pred in zip(test, fold_pred, strict=True)}
        )
    pred = [predictions[item.opaque_id] for item in items]
    gold = [item.label for item in items]
    return {
        "candidate": {
            "provider": "sklearn_control",
            "model": "speaker-normalized-acoustics-logreg",
            "C": c_value,
            "seed": seed,
        },
        "metrics": classification_report(gold, pred, LABELS),
        "bootstrap": cluster_bootstrap_accuracy_f1(
            gold,
            pred,
            [item.speaker for item in items],
            LABELS,
            seed=seed,
        ),
        "latency": latency_report(latencies),
        "predictions": [
            {"id": item.opaque_id, "label": predictions[item.opaque_id]} for item in items
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--hikia-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--C", type=float, default=1.0)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    result = run_loso(args.hikia_root, c_value=args.C, seed=args.seed)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({**result["candidate"], **result["metrics"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
