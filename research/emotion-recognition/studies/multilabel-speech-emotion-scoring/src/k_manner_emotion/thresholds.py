"""validation 전용 감정별 threshold freeze."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import numpy as np
from sklearn.metrics import precision_recall_fscore_support

from .contract import EMOTIONS


@dataclass(frozen=True, slots=True)
class ThresholdResult:
    thresholds: tuple[float | None, ...]
    feasible: tuple[bool, ...]
    precision_floor: float
    min_predicted_positive: int


def select_thresholds(
    hard_positive: Sequence[Sequence[int | bool]],
    hard_mask: Sequence[Sequence[int | bool]],
    scores: Sequence[Sequence[float]],
    *,
    precision_floor: float = 0.60,
    min_predicted_positive: int = 50,
    require_above_prevalence: bool = True,
    min_precision_lift: float = 0.01,
    grid: Sequence[float] | None = None,
) -> ThresholdResult:
    gold = np.asarray(hard_positive, dtype=bool)
    mask = np.asarray(hard_mask, dtype=bool)
    pred = np.asarray(scores, dtype=float)
    if gold.shape != mask.shape or gold.shape != pred.shape or gold.ndim != 2:
        raise ValueError("gold/mask/scores shape이 다릅니다")
    if gold.shape[1] != len(EMOTIONS):
        raise ValueError("감정 차원이 계약과 다릅니다")
    if not 0 < precision_floor <= 1:
        raise ValueError("precision_floor는 (0, 1]이어야 합니다")
    if min_predicted_positive < 1:
        raise ValueError("min_predicted_positive는 1 이상이어야 합니다")
    if not 0 <= min_precision_lift <= 1:
        raise ValueError("min_precision_lift는 [0, 1]이어야 합니다")
    candidates = np.asarray(grid if grid is not None else np.linspace(0.01, 0.99, 99), dtype=float)
    selected: list[float | None] = []
    feasible: list[bool] = []
    for index in range(len(EMOTIONS)):
        valid = mask[:, index]
        prevalence = float(gold[valid, index].mean()) if valid.any() else 0.0
        best: tuple[float, float, float] | None = None
        for threshold in candidates:
            y_true = gold[valid, index]
            y_pred = pred[valid, index] >= threshold
            if int(y_pred.sum()) < min_predicted_positive:
                continue
            precision, _, f2, _ = precision_recall_fscore_support(
                y_true, y_pred, average="binary", beta=2, zero_division=0
            )
            if precision < precision_floor or (
                require_above_prevalence
                and precision < prevalence + min_precision_lift
            ):
                continue
            candidate = (float(f2), float(precision), -float(threshold))
            if best is None or candidate > best:
                best = candidate
        if best is None:
            selected.append(None)
            feasible.append(False)
        else:
            selected.append(-best[2])
            feasible.append(True)
    return ThresholdResult(
        tuple(selected), tuple(feasible), precision_floor, min_predicted_positive
    )
