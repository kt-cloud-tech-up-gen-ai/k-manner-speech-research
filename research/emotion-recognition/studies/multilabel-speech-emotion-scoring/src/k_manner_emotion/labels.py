"""평가자 선택을 soft target과 masked hard gold로 변환한다."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Iterable, Sequence

import numpy as np

from .contract import EMOTIONS, HardGold, PanelContract, canonical_emotion


@dataclass(frozen=True, slots=True)
class GoldRecord:
    panel_name: str
    human_mean: tuple[float, ...]
    vote_counts: tuple[int, ...]
    hard_gold: tuple[HardGold, ...]
    hard_mask: tuple[bool, ...]
    valid_raters: int


@dataclass(frozen=True, slots=True)
class QuarantineRecord:
    item_id: str
    reason: str
    detail: str


def _normalize_selections(
    selections: Sequence[Iterable[str]], panel: PanelContract
) -> list[frozenset[str]]:
    if len(selections) != panel.expected_raters:
        raise ValueError(
            f"{panel.name}: 평가자 수 {len(selections)} != {panel.expected_raters}"
        )
    normalized: list[frozenset[str]] = []
    for rater_index, raw_labels in enumerate(selections, start=1):
        labels = frozenset(canonical_emotion(value) for value in raw_labels)
        if panel.selection_mode == "single" and len(labels) != 1:
            raise ValueError(
                f"{panel.name}: 평가자 {rater_index}의 단일선택 수가 {len(labels)}개"
            )
        normalized.append(labels)
    return normalized


def build_gold(
    selections: Sequence[Iterable[str]], panel: PanelContract
) -> GoldRecord:
    """하나의 고정 패널 안에서 gold를 만든다. 서로 다른 패널은 합치지 않는다."""

    normalized = _normalize_selections(selections, panel)
    counts = Counter(label for selected in normalized for label in selected)
    vote_counts = tuple(counts.get(label, 0) for label in EMOTIONS)
    means = tuple(count / panel.expected_raters for count in vote_counts)
    hard: tuple[HardGold, ...] = tuple(
        "negative" if count == 0 else "ambiguous" if count == 1 else "positive"
        for count in vote_counts
    )
    mask = tuple(value != "ambiguous" for value in hard)
    return GoldRecord(panel.name, means, vote_counts, hard, mask, panel.expected_raters)


def quarantine_or_gold(
    item_id: str,
    selections: Sequence[Iterable[str]],
    panel: PanelContract,
) -> tuple[GoldRecord | None, QuarantineRecord | None]:
    try:
        return build_gold(selections, panel), None
    except (TypeError, ValueError) as exc:
        return None, QuarantineRecord(item_id, "invalid_panel", str(exc))


def raw_binary_agreement(records: Sequence[Sequence[Iterable[str]]], panel: PanelContract) -> dict[str, float]:
    """감정별 평가자 쌍의 binary raw agreement."""

    if not records:
        raise ValueError("agreement 계산에는 항목이 필요합니다")
    result: dict[str, float] = {}
    for emotion in EMOTIONS:
        agreeing = 0
        pairs = 0
        for selections in records:
            normalized = _normalize_selections(selections, panel)
            values = [emotion in selected for selected in normalized]
            for left in range(len(values)):
                for right in range(left + 1, len(values)):
                    agreeing += int(values[left] == values[right])
                    pairs += 1
        result[emotion] = agreeing / pairs
    return result


def gwet_ac1(records: Sequence[Sequence[Iterable[str]]], panel: PanelContract) -> dict[str, float]:
    """감정별 이진 Gwet AC1을 계산한다."""

    observed = raw_binary_agreement(records, panel)
    result: dict[str, float] = {}
    for emotion in EMOTIONS:
        values: list[int] = []
        for selections in records:
            normalized = _normalize_selections(selections, panel)
            values.extend(int(emotion in selected) for selected in normalized)
        prevalence = float(np.mean(values))
        chance = 2.0 * prevalence * (1.0 - prevalence)
        result[emotion] = (
            1.0 if chance == 1.0 and observed[emotion] == 1.0
            else (observed[emotion] - chance) / (1.0 - chance)
        )
    return result
