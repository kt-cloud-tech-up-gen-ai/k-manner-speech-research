"""동일 split에서 비교하는 prevalence·one-vs-rest baseline."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import numpy as np
from sklearn.linear_model import LogisticRegression

from .contract import EMOTIONS


@dataclass(slots=True)
class PrevalenceBaseline:
    prevalence_: np.ndarray | None = None

    def fit(self, human_mean: Sequence[Sequence[float]]) -> "PrevalenceBaseline":
        targets = np.asarray(human_mean, dtype=float)
        if targets.ndim != 2 or targets.shape[1] != len(EMOTIONS) or len(targets) == 0:
            raise ValueError("human_mean shape이 잘못되었습니다")
        self.prevalence_ = targets.mean(axis=0)
        return self

    def predict(self, n_items: int) -> np.ndarray:
        if self.prevalence_ is None:
            raise RuntimeError("baseline이 fit되지 않았습니다")
        return np.repeat(self.prevalence_[None, :], n_items, axis=0)


class OneVsRestLogistic:
    """ambiguous 셀을 제외해 감정별 독립 logistic head를 학습한다."""

    def __init__(self, *, seed: int = 42) -> None:
        self.seed = seed
        self.models: list[LogisticRegression | float] = []
        self.feature_mean: np.ndarray | None = None
        self.feature_scale: np.ndarray | None = None

    def fit(
        self,
        features: Sequence[Sequence[float]],
        hard_positive: Sequence[Sequence[int | bool]],
        hard_mask: Sequence[Sequence[int | bool]],
    ) -> "OneVsRestLogistic":
        x = np.asarray(features, dtype=float)
        gold = np.asarray(hard_positive, dtype=bool)
        mask = np.asarray(hard_mask, dtype=bool)
        if x.ndim != 2 or gold.shape != mask.shape or gold.shape != (len(x), len(EMOTIONS)):
            raise ValueError("baseline 입력 shape이 잘못되었습니다")
        self.feature_mean = x.mean(axis=0)
        self.feature_scale = x.std(axis=0)
        self.feature_scale[self.feature_scale == 0] = 1.0
        x = (x - self.feature_mean) / self.feature_scale
        self.models = []
        for index in range(len(EMOTIONS)):
            valid = mask[:, index]
            y = gold[valid, index].astype(int)
            if len(np.unique(y)) < 2:
                self.models.append(float(y[0]) if len(y) else 0.0)
                continue
            model = LogisticRegression(
                class_weight="balanced", max_iter=1000, random_state=self.seed
            ).fit(x[valid], y)
            self.models.append(model)
        return self

    def predict(self, features: Sequence[Sequence[float]]) -> np.ndarray:
        if len(self.models) != len(EMOTIONS):
            raise RuntimeError("baseline이 fit되지 않았습니다")
        x = np.asarray(features, dtype=float)
        if self.feature_mean is None or self.feature_scale is None:
            raise RuntimeError("feature scaler가 fit되지 않았습니다")
        x = (x - self.feature_mean) / self.feature_scale
        columns = []
        for model in self.models:
            if isinstance(model, float):
                columns.append(np.full(len(x), model))
            else:
                columns.append(model.predict_proba(x)[:, 1])
        return np.column_stack(columns)

