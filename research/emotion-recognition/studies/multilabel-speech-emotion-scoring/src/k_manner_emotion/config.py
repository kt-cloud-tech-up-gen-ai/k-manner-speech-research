"""재현 설정 로더."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

SEEDS = (17, 42, 101, 916, 2026)


@dataclass(frozen=True, slots=True)
class StudyConfig:
    split_seed: int = 42
    seeds: tuple[int, ...] = SEEDS
    max_audio_seconds: float = 300.0
    max_audio_bytes: int = 50 * 1024 * 1024
    max_window_seconds: float = 30.0
    precision_floor: float = 0.60

    @classmethod
    def from_mapping(cls, raw: dict[str, Any]) -> "StudyConfig":
        config = cls(
            split_seed=int(raw.get("split_seed", 42)),
            seeds=tuple(int(seed) for seed in raw.get("seeds", SEEDS)),
            max_audio_seconds=float(raw.get("max_audio_seconds", 300.0)),
            max_audio_bytes=int(raw.get("max_audio_bytes", 50 * 1024 * 1024)),
            max_window_seconds=float(raw.get("max_window_seconds", 30.0)),
            precision_floor=float(raw.get("precision_floor", 0.60)),
        )
        if not config.seeds or any(seed < 0 for seed in config.seeds):
            raise ValueError("seed는 하나 이상의 0 이상 정수여야 합니다")
        if not 0 < config.precision_floor <= 1:
            raise ValueError("precision_floor는 (0, 1] 범위여야 합니다")
        return config


def load_config(path: str | Path) -> StudyConfig:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    if not isinstance(raw, dict):
        raise ValueError("설정 루트는 mapping이어야 합니다")
    return StudyConfig.from_mapping(raw)

