"""soft/hard 멀티라벨 지표와 검증 규칙."""

from __future__ import annotations

from typing import Any, Sequence

import numpy as np
from sklearn.metrics import average_precision_score, precision_recall_fscore_support

from .contract import EMOTIONS


def _matrix(values: Sequence[Sequence[float]], name: str) -> np.ndarray:
    matrix = np.asarray(values, dtype=float)
    if matrix.ndim != 2 or matrix.shape[1] != len(EMOTIONS):
        raise ValueError(f"{name} shape은 (n, {len(EMOTIONS)})여야 합니다")
    if not np.isfinite(matrix).all():
        raise ValueError(f"{name}에 유한하지 않은 값이 있습니다")
    return matrix


def macro_brier(
    human_mean: Sequence[Sequence[float]], scores: Sequence[Sequence[float]]
) -> dict[str, Any]:
    gold = _matrix(human_mean, "human_mean")
    pred = _matrix(scores, "scores")
    if gold.shape != pred.shape or gold.shape[0] == 0:
        raise ValueError("gold/pred shape이 다르거나 비어 있습니다")
    if ((gold < 0) | (gold > 1)).any() or ((pred < 0) | (pred > 1)).any():
        raise ValueError("Brier 입력은 [0, 1] 범위여야 합니다")
    per_class = np.mean(np.square(pred - gold), axis=0)
    return {
        "class_macro_brier": float(np.mean(per_class)),
        "per_class_brier": {
            emotion: float(per_class[index]) for index, emotion in enumerate(EMOTIONS)
        },
    }


def masked_hard_metrics(
    hard_positive: Sequence[Sequence[int | bool]],
    hard_mask: Sequence[Sequence[int | bool]],
    scores: Sequence[Sequence[float]],
    thresholds: Sequence[float],
) -> dict[str, Any]:
    gold = _matrix(hard_positive, "hard_positive").astype(bool)
    mask = _matrix(hard_mask, "hard_mask").astype(bool)
    pred_scores = _matrix(scores, "scores")
    threshold_values = np.asarray(thresholds, dtype=float)
    if gold.shape != mask.shape or gold.shape != pred_scores.shape:
        raise ValueError("hard gold/mask/scores shape이 다릅니다")
    if threshold_values.shape != (len(EMOTIONS),):
        raise ValueError("threshold 수가 감정 수와 다릅니다")
    decisions = pred_scores >= threshold_values
    per_class: dict[str, dict[str, float | int]] = {}
    aps: list[float] = []
    f2s: list[float] = []
    for index, emotion in enumerate(EMOTIONS):
        valid = mask[:, index]
        if not valid.any():
            per_class[emotion] = {"support": 0, "masked": int(len(valid)), "ap": float("nan")}
            continue
        y_true = gold[valid, index]
        y_pred = decisions[valid, index]
        precision, recall, f2, _ = precision_recall_fscore_support(
            y_true,
            y_pred,
            average="binary",
            beta=2,
            zero_division=0,
        )
        ap = float(average_precision_score(y_true, pred_scores[valid, index])) if y_true.any() else 0.0
        f2s.append(float(f2))
        aps.append(ap)
        per_class[emotion] = {
            "precision": float(precision),
            "recall": float(recall),
            "f2": float(f2),
            "ap": ap,
            "support": int(y_true.sum()),
            "underpowered": bool(y_true.sum() < 50),
            "n_valid": int(valid.sum()),
            "masked": int((~valid).sum()),
        }
    if not f2s:
        raise ValueError("hard metric에 유효한 감정 셀이 없습니다")
    return {
        "macro_f2": float(np.mean(f2s)),
        "macro_map": float(np.mean(aps)),
        "per_class": per_class,
    }


def invalid_prediction_rate(scores: Sequence[Sequence[float]]) -> float:
    matrix = np.asarray(scores, dtype=float)
    if matrix.ndim != 2 or matrix.shape[0] == 0:
        raise ValueError("prediction matrix가 비어 있거나 2차원이 아닙니다")
    invalid_rows = (~np.isfinite(matrix)).any(axis=1) | (matrix < 0).any(axis=1) | (matrix > 1).any(axis=1)
    return float(np.mean(invalid_rows))
