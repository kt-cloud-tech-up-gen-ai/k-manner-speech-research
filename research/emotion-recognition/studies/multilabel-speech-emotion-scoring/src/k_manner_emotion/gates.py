"""timeline·storage headroom·최종 출시 상태의 결정적 gate."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from .contract import EMOTIONS


@dataclass(frozen=True, slots=True)
class TimelineEvidence:
    korean_native_audio: bool
    timestamp_resolution_sec: float | None
    changing_files: int
    timed_positive_per_emotion: Mapping[str, int]
    compatible_license: bool
    leak_free_split_possible: bool


def timeline_status(evidence: TimelineEvidence) -> tuple[str, str | None]:
    eligible = (
        evidence.korean_native_audio
        and evidence.timestamp_resolution_sec is not None
        and evidence.timestamp_resolution_sec <= 1.0
        and evidence.changing_files >= 50
        and evidence.compatible_license
        and evidence.leak_free_split_possible
        and set(evidence.timed_positive_per_emotion) == set(EMOTIONS)
        and min(evidence.timed_positive_per_emotion.values()) >= 20
    )
    if eligible:
        return "go", None
    return "deferred", "temporal emotion labels unavailable or ineligible"


def disk_headroom_ok(
    *, required_model_bytes: int, working_set_bytes: int, available_bytes: int
) -> bool:
    if min(required_model_bytes, working_set_bytes, available_bytes) < 0:
        raise ValueError("byte 값은 음수일 수 없습니다")
    return required_model_bytes * 1.2 + working_set_bytes < available_bytes


def final_status(gates: Mapping[str, bool]) -> str:
    if not gates:
        raise ValueError("최종 판정할 gate가 없습니다")
    return "release-approved" if all(gates.values()) else "research-complete/model-not-approved"
