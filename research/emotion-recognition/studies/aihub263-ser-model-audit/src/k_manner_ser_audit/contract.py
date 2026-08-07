"""데이터 계약: gold JSONL의 라벨 공간과 표현을 한 곳에서 고정한다.

라벨 튜플을 다른 study에서 복사해 오지 않는다. `gemini-ser-audit/run_audit.py`는
`angry`를 쓰지만 gold는 `anger`를 쓴다. 두 트랙 모두 이 모듈만 import 한다.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

# gold `hard_gold`/`vote_counts`/`human_mean` 키와 정확히 일치한다.
LABELS: tuple[str, ...] = (
    "anger",
    "disgust",
    "fear",
    "happiness",
    "neutral",
    "sadness",
    "surprise",
)

# vote_counts >= POSITIVE_VOTE_THRESHOLD 를 양성으로 본다(기존 멀티라벨 프로토콜 계승).
POSITIVE_VOTE_THRESHOLD = 2

# 1표만 받은 셀은 ambiguous 로 보고 F2/mAP 에서 mask 한다.
AMBIGUOUS_VOTE = 1

FOLD_MEMBERSHIPS = ("train", "validation", "test", "excluded_same_transcript")

_FOLD_KEY_TO_MEMBERSHIP = {
    "train_ids": "train",
    "validation_ids": "validation",
    "test_ids": "test",
    "excluded_same_transcript_ids": "excluded_same_transcript",
}


class ContractError(ValueError):
    """gold/folds 가 계약을 위반했을 때 조용히 통과시키지 않는다."""


HARD_GOLD_VALUES = ("negative", "ambiguous", "positive")


def parse_hard_gold(
    raw: dict[str, str], hard_mask: dict[str, bool] | None = None
) -> dict[str, bool]:
    """3-값 `hard_gold` 문자열을 "양성인가" bool 로 변환한다.

    gold 의 `hard_gold` 는 `negative`(0표) / `ambiguous`(1표) / `positive`(2표 이상)이다.
    셋 다 truthy 인 문자열이라 원본을 그대로 조건식에 쓰면 전부 양성이 된다.
    로딩 시점에 반드시 이 함수를 통과시켜 downstream 이 문자열을 보지 않게 한다.
    `ambiguous` 는 여기서 False 로 접히므로, F2·mAP 계산은 반드시 `hard_mask` 와 함께 써야 한다.
    """
    parsed: dict[str, bool] = {}
    for label in LABELS:
        if label not in raw:
            raise ContractError(f"hard_gold에 라벨 누락: {label}")
        value = raw[label]
        if value not in HARD_GOLD_VALUES:
            raise ContractError(f"hard_gold[{label}] 예상 밖 값: {value!r}")
        parsed[label] = value == "positive"
        if hard_mask is not None and hard_mask[label] != (value != "ambiguous"):
            raise ContractError(
                f"hard_mask[{label}]={hard_mask[label]} 가 hard_gold={value!r} 와 불일치"
            )
    unknown = set(raw) - set(LABELS)
    if unknown:
        raise ContractError(f"hard_gold에 미지의 라벨: {sorted(unknown)}")
    return parsed


def check_label_keys(raw: dict[str, Any], field: str) -> None:
    if set(raw) != set(LABELS):
        raise ContractError(
            f"{field} 라벨 집합 불일치: {sorted(raw)} != {sorted(LABELS)}"
        )


def load_gold(path: Path) -> list[dict[str, Any]]:
    """gold JSONL 을 읽고 라벨 계약을 검증한다."""
    items: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as handle:
        for lineno, line in enumerate(handle, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as error:
                raise ContractError(f"{path}:{lineno} JSON 파싱 실패") from error
            check_label_keys(obj["vote_counts"], f"{path}:{lineno} vote_counts")
            check_label_keys(obj["human_mean"], f"{path}:{lineno} human_mean")
            check_label_keys(obj["hard_mask"], f"{path}:{lineno} hard_mask")
            obj["hard_positive"] = parse_hard_gold(obj["hard_gold"], obj["hard_mask"])
            items.append(obj)
    if not items:
        raise ContractError(f"{path} 가 비어 있다")
    return items


def gold_prevalence(items: list[dict[str, Any]]) -> dict[str, int]:
    """라벨별 양성(vote >= 2) 항목 수."""
    counts = {label: 0 for label in LABELS}
    for item in items:
        for label in LABELS:
            if item["vote_counts"][label] >= POSITIVE_VOTE_THRESHOLD:
                counts[label] += 1
    return counts


def tie_break_order(items: list[dict[str, Any]]) -> tuple[str, ...]:
    """단일라벨 동점 시 우선순위: gold 전체 prevalence 내림차순, 동수면 라벨명 오름차순."""
    prevalence = gold_prevalence(items)
    return tuple(sorted(LABELS, key=lambda label: (-prevalence[label], label)))


def single_label(
    vote_counts: dict[str, int], priority: tuple[str, ...]
) -> tuple[str, bool]:
    """최빈 감정과 동점 여부를 반환한다."""
    top = max(vote_counts[label] for label in LABELS)
    winners = [label for label in LABELS if vote_counts[label] == top]
    return min(winners, key=priority.index), len(winners) > 1


def load_fold_membership(path: Path) -> dict[str, list[str]]:
    """item_id -> fold 별 소속(3개 fold, 각각 4-값 중 하나).

    fold 는 leave-one-release-out 이며 train/validation/test 의 합집합이 전체가 아니다.
    `excluded_same_transcript_ids` 를 네 번째 값으로 포함해야 전체를 덮는다.
    """
    payload = json.loads(path.read_text(encoding="utf-8"))
    folds = payload["folds"]
    membership: dict[str, list[str]] = {}
    for index, fold in enumerate(folds):
        seen: set[str] = set()
        for key, name in _FOLD_KEY_TO_MEMBERSHIP.items():
            for item_id in fold[key]:
                if item_id in seen:
                    raise ContractError(f"fold{index} 에서 중복 id: {item_id}")
                seen.add(item_id)
                membership.setdefault(item_id, [""] * len(folds))[index] = name
    incomplete = [k for k, v in membership.items() if any(m == "" for m in v)]
    if incomplete:
        raise ContractError(
            f"{len(incomplete)}개 항목의 fold_membership 이 비었다 (예: {incomplete[0]})"
        )
    return membership
