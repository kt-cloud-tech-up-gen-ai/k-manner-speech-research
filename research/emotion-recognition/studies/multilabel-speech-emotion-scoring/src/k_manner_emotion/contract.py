"""버전이 고정된 라벨·계보 계약."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Literal

CONTRACT_VERSION = "1.0.0"
EMOTIONS = (
    "anger",
    "sadness",
    "neutral",
    "happiness",
    "fear",
    "disgust",
    "surprise",
)

_ALIASES = {
    "anger": "anger",
    "angry": "anger",
    "분노": "anger",
    "sadness": "sadness",
    "sad": "sadness",
    "슬픔": "sadness",
    "neutral": "neutral",
    "중립": "neutral",
    "happiness": "happiness",
    "happy": "happiness",
    "기쁨": "happiness",
    "fear": "fear",
    "공포": "fear",
    "disgust": "disgust",
    "혐오": "disgust",
    "surprise": "surprise",
    "놀람": "surprise",
}


class UsageTier(StrEnum):
    COMMERCIAL_COMPATIBLE = "commercial-compatible"
    RESEARCH_RESTRICTED = "research-restricted"
    EXCLUDED = "excluded"


class SourceKind(StrEnum):
    NATURAL = "natural"
    SYNTHETIC = "synthetic"


HardGold = Literal["negative", "ambiguous", "positive"]


@dataclass(frozen=True, slots=True)
class PanelContract:
    name: str
    expected_raters: int
    selection_mode: Literal["single", "multi"]


AIHUB_PANEL = PanelContract("aihub263", 5, "single")
NEW_HUMAN_PANEL = PanelContract("new-human", 4, "multi")


def canonical_emotion(value: str) -> str:
    """공식 7감정 별칭을 계약 라벨로 정규화한다."""

    normalized = value.strip().lower()
    try:
        return _ALIASES[normalized]
    except KeyError as exc:
        raise ValueError(f"허용되지 않은 감정 라벨: {value!r}") from exc


def stricter_tier(left: UsageTier, right: UsageTier) -> UsageTier:
    order = {
        UsageTier.COMMERCIAL_COMPATIBLE: 0,
        UsageTier.RESEARCH_RESTRICTED: 1,
        UsageTier.EXCLUDED: 2,
    }
    return left if order[left] >= order[right] else right

