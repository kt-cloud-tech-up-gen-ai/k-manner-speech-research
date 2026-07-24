"""분류 품질과 end-to-end 지연 지표."""

from __future__ import annotations

import math
from collections import Counter
from typing import Any, Iterable, Sequence

import numpy as np
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    confusion_matrix,
    f1_score,
    precision_recall_fscore_support,
)


def classification_report(
    gold: Sequence[str],
    pred: Sequence[str | None],
    labels: Sequence[str],
) -> dict[str, Any]:
    if len(gold) != len(pred):
        raise ValueError("gold/pred 길이가 다릅니다")
    if not gold:
        raise ValueError("빈 평가 집합입니다")
    label_set = set(labels)
    invalid = sum(p not in label_set for p in pred)
    scored_pred = [p if p in label_set else "__invalid__" for p in pred]
    precision, recall, per_f1, support = precision_recall_fscore_support(
        gold,
        scored_pred,
        labels=list(labels),
        zero_division=0,
    )
    return {
        "n": len(gold),
        "invalid_count": invalid,
        "invalid_rate": round(invalid / len(gold), 6),
        "accuracy": round(float(accuracy_score(gold, scored_pred)), 6),
        "macro_f1": round(
            float(f1_score(gold, scored_pred, labels=list(labels), average="macro", zero_division=0)),
            6,
        ),
        "weighted_f1": round(
            float(
                f1_score(
                    gold,
                    scored_pred,
                    labels=list(labels),
                    average="weighted",
                    zero_division=0,
                )
            ),
            6,
        ),
        "balanced_accuracy": round(float(balanced_accuracy_score(gold, scored_pred)), 6),
        "per_class": {
            label: {
                "precision": round(float(precision[i]), 6),
                "recall": round(float(recall[i]), 6),
                "f1": round(float(per_f1[i]), 6),
                "support": int(support[i]),
            }
            for i, label in enumerate(labels)
        },
        "confusion_matrix": {
            "labels": list(labels),
            "rows_gold_cols_pred": confusion_matrix(
                gold, scored_pred, labels=list(labels)
            ).tolist(),
        },
    }


def latency_report(latencies_sec: Iterable[float]) -> dict[str, float | int]:
    values = np.asarray(list(latencies_sec), dtype=float)
    if values.size == 0 or not np.isfinite(values).all() or (values < 0).any():
        raise ValueError("지연값은 유한한 0 이상 수치여야 합니다")
    return {
        "n": int(values.size),
        "mean_sec": round(float(values.mean()), 6),
        "p50_sec": round(float(np.percentile(values, 50)), 6),
        "p95_sec": round(float(np.percentile(values, 95)), 6),
        "max_sec": round(float(values.max()), 6),
    }


def cluster_bootstrap_accuracy_f1(
    gold: Sequence[str],
    pred: Sequence[str | None],
    clusters: Sequence[str],
    labels: Sequence[str],
    *,
    n_boot: int = 2000,
    seed: int = 42,
) -> dict[str, Any]:
    if not (len(gold) == len(pred) == len(clusters)):
        raise ValueError("gold/pred/clusters 길이가 다릅니다")
    cluster_to_idx: dict[str, list[int]] = {}
    for idx, cluster in enumerate(clusters):
        cluster_to_idx.setdefault(cluster, []).append(idx)
    cluster_names = sorted(cluster_to_idx)
    if len(cluster_names) < 2:
        raise ValueError("cluster bootstrap에는 cluster가 2개 이상 필요합니다")
    rng = np.random.default_rng(seed)
    stats: list[tuple[float, float]] = []
    for _ in range(n_boot):
        sampled = rng.choice(cluster_names, size=len(cluster_names), replace=True)
        idx = [i for cluster in sampled for i in cluster_to_idx[str(cluster)]]
        report = classification_report(
            [gold[i] for i in idx],
            [pred[i] for i in idx],
            labels,
        )
        stats.append((report["accuracy"], report["macro_f1"]))
    arr = np.asarray(stats, dtype=float)
    return {
        "unit": "speaker",
        "n_clusters": len(cluster_names),
        "n_boot": n_boot,
        "accuracy_95ci": [round(float(v), 6) for v in np.percentile(arr[:, 0], [2.5, 97.5])],
        "macro_f1_95ci": [round(float(v), 6) for v in np.percentile(arr[:, 1], [2.5, 97.5])],
    }


def majority_vote(
    repeats: Sequence[Sequence[str | None]],
    labels: Sequence[str],
) -> list[str | None]:
    if not repeats:
        raise ValueError("repeat가 없습니다")
    n = len(repeats[0])
    if any(len(rep) != n for rep in repeats):
        raise ValueError("repeat 길이가 다릅니다")
    allowed = set(labels)
    out: list[str | None] = []
    for values in zip(*repeats, strict=True):
        counts = Counter(value for value in values if value in allowed)
        if not counts:
            out.append(None)
            continue
        best_count = max(counts.values())
        winners = sorted(label for label, count in counts.items() if count == best_count)
        out.append(winners[0] if len(winners) == 1 else None)
    return out
