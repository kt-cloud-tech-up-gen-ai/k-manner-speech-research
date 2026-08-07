"""상업 모델 export의 데이터·checkpoint 계보 차단."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .contract import UsageTier


@dataclass(frozen=True, slots=True)
class DatasetLineage:
    dataset_id: str
    version: str
    usage_tier: UsageTier
    commercial_training_allowed: bool
    commercial_evaluation_allowed: bool
    content_digest: str


@dataclass(frozen=True, slots=True)
class ModelLineage:
    model_id: str
    revision: str
    license_id: str
    commercial_use_allowed: bool
    parent_checkpoint_tiers: tuple[UsageTier, ...] = ()


def assert_commercial_export(
    training_data: Iterable[DatasetLineage],
    evaluation_data: Iterable[DatasetLineage],
    model: ModelLineage,
) -> None:
    training = list(training_data)
    evaluation = list(evaluation_data)
    if not training:
        raise ValueError("상업 export에는 학습 데이터 계보가 필요합니다")
    if not evaluation:
        raise ValueError("상업 export에는 실제 평가 데이터 계보가 필요합니다")
    if not model.commercial_use_allowed:
        raise ValueError("base model 상업 사용 권한이 확인되지 않았습니다")
    if any(tier != UsageTier.COMMERCIAL_COMPATIBLE for tier in model.parent_checkpoint_tiers):
        raise ValueError("parent checkpoint에 제한 계보가 있습니다")
    for dataset in training:
        if dataset.usage_tier != UsageTier.COMMERCIAL_COMPATIBLE or not dataset.commercial_training_allowed:
            raise ValueError(f"상업 학습 불가 데이터: {dataset.dataset_id}@{dataset.version}")
    for dataset in evaluation:
        if dataset.usage_tier != UsageTier.COMMERCIAL_COMPATIBLE or not dataset.commercial_evaluation_allowed:
            raise ValueError(f"상업 평가 불가 데이터: {dataset.dataset_id}@{dataset.version}")

