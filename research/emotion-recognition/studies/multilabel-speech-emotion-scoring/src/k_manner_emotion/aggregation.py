"""window score를 전체 파일 점수로 집계한다."""

from __future__ import annotations

from typing import Literal, Sequence

import numpy as np

from .contract import EMOTIONS

Aggregation = Literal["duration_weighted_mean", "max", "noisy_or"]


def aggregate_scores(
    scores: Sequence[Sequence[float]],
    durations_sec: Sequence[float],
    *,
    method: Aggregation = "duration_weighted_mean",
) -> tuple[float, ...]:
    matrix = np.asarray(scores, dtype=float)
    durations = np.asarray(durations_sec, dtype=float)
    if matrix.ndim != 2 or matrix.shape[1] != len(EMOTIONS) or matrix.shape[0] == 0:
        raise ValueError("window score shape이 잘못되었습니다")
    if durations.shape != (matrix.shape[0],) or (durations <= 0).any():
        raise ValueError("window duration이 잘못되었습니다")
    if not np.isfinite(matrix).all() or ((matrix < 0) | (matrix > 1)).any():
        raise ValueError("window score는 유한한 [0, 1] 값이어야 합니다")
    if method == "duration_weighted_mean":
        result = np.average(matrix, axis=0, weights=durations)
    elif method == "max":
        result = np.max(matrix, axis=0)
    elif method == "noisy_or":
        result = 1.0 - np.prod(1.0 - matrix, axis=0)
    else:
        raise ValueError(f"알 수 없는 aggregation: {method}")
    return tuple(float(value) for value in result)

