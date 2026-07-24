"""Hi,KIA를 누수 없는 공통 표현 벤치마크로 고정한다."""

from __future__ import annotations

import csv
import hashlib
import json
import math
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Iterable

import numpy as np

from poc.acoustics.extract import extract

LABELS = ("angry", "happy", "neutral", "sad")
KNOWN_DUPLICATE = frozenset({"F5_S03_1_a", "F5_S03_4_a"})
FEATURE_KEYS = (
    "duration_sec",
    "f0_mean_hz",
    "f0_std_hz",
    "f0_range_semitones",
    "intensity_mean_db",
    "intensity_std_db",
    "voiced_ratio",
    "speech_rate_syll_per_sec",
    "articulation_rate_syll_per_sec",
    "pause_count",
    "pause_total_sec",
    "longest_pause_sec",
    "final_f0_slope_semitones_per_sec",
)


@dataclass(slots=True)
class HikiaItem:
    opaque_id: str
    source_id: str
    speaker: str
    gender: str
    scene: str
    trial: int
    label: str
    wav_path: str
    features: dict[str, float]
    speaker_z: dict[str, float]

    def model_input(self) -> dict[str, Any]:
        """라벨·화자·파일명 누수 없이 모델에 줄 수 있는 필드만 반환한다."""
        return {
            "id": self.opaque_id,
            "acoustics": self.features,
            "speaker_relative_z": self.speaker_z,
        }


def _opaque_id(source_id: str) -> str:
    return "hk_" + hashlib.sha256(source_id.encode("utf-8")).hexdigest()[:12]


def _finite_number(value: Any) -> float:
    out = float(value)
    if not math.isfinite(out):
        raise ValueError(f"비유한 특징값: {value!r}")
    return out


def load_hikia(
    root: Path,
    *,
    drop_known_duplicate: bool = True,
) -> list[HikiaItem]:
    annotation_path = root / "annotation" / "annotation.csv"
    wav_dir = root / "wav"
    rows: list[dict[str, str]] = []
    with annotation_path.open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))

    seen: set[str] = set()
    raw_items: list[HikiaItem] = []
    for row in rows:
        source_id = row[""].strip()
        if not source_id or source_id in seen:
            raise ValueError(f"중복되거나 빈 source ID: {source_id!r}")
        seen.add(source_id)
        if drop_known_duplicate and source_id == "F5_S03_4_a":
            continue
        label = row["emo"].strip()
        if label not in LABELS:
            raise ValueError(f"알 수 없는 라벨: {label!r}")
        wav_path = wav_dir / f"{source_id}.wav"
        if not wav_path.exists():
            raise FileNotFoundError(wav_path)
        summary = extract(str(wav_path)).summary()
        features = {key: _finite_number(summary[key]) for key in FEATURE_KEYS}
        raw_items.append(
            HikiaItem(
                opaque_id=_opaque_id(source_id),
                source_id=source_id,
                speaker=row["gen_pid"].strip(),
                gender=row["gender"].strip(),
                scene=row["scene"].strip(),
                trial=int(row["trial"]),
                label=label,
                wav_path=str(wav_path),
                features=features,
                speaker_z={},
            )
        )

    by_speaker: dict[str, list[HikiaItem]] = defaultdict(list)
    for item in raw_items:
        by_speaker[item.speaker].append(item)
    for items in by_speaker.values():
        matrix = np.asarray(
            [[item.features[key] for key in FEATURE_KEYS] for item in items],
            dtype=float,
        )
        means = matrix.mean(axis=0)
        stds = matrix.std(axis=0)
        stds = np.where(stds < 1e-9, 1.0, stds)
        for item, row in zip(items, matrix, strict=True):
            item.speaker_z = {
                key: round(float(value), 4)
                for key, value in zip(FEATURE_KEYS, (row - means) / stds, strict=True)
            }
    return sorted(raw_items, key=lambda item: item.opaque_id)


def stratified_panel(items: Iterable[HikiaItem], n: int, seed: int) -> list[HikiaItem]:
    """화자×감정 strata를 round-robin해 결정적인 개발 패널을 만든다."""
    items = list(items)
    if n > len(items):
        raise ValueError(f"요청 패널 {n} > 전체 {len(items)}")
    rng = np.random.default_rng(seed)
    buckets: dict[tuple[str, str], list[HikiaItem]] = defaultdict(list)
    for item in items:
        buckets[(item.speaker, item.label)].append(item)
    for bucket in buckets.values():
        rng.shuffle(bucket)

    selected: list[HikiaItem] = []
    keys = sorted(buckets)
    while len(selected) < n:
        progressed = False
        for key in keys:
            if buckets[key] and len(selected) < n:
                selected.append(buckets[key].pop())
                progressed = True
        if not progressed:
            break
    if len(selected) != n:
        raise RuntimeError(f"패널 생성 실패: {len(selected)} != {n}")
    return sorted(selected, key=lambda item: item.opaque_id)


def manifest_payload(items: Iterable[HikiaItem], *, include_gold: bool) -> dict[str, Any]:
    items = list(items)
    public_items = [item.model_input() for item in items]
    payload: dict[str, Any] = {
        "schema_version": 1,
        "dataset": "Hi_KIA",
        "labels": list(LABELS),
        "items": public_items,
    }
    if include_gold:
        payload["gold"] = {
            item.opaque_id: {
                "label": item.label,
                "speaker": item.speaker,
                "gender": item.gender,
                "source_id": item.source_id,
                "wav_path": item.wav_path,
            }
            for item in items
        }
    canonical = json.dumps(public_items, sort_keys=True, ensure_ascii=False).encode()
    payload["item_set_sha256"] = hashlib.sha256(canonical).hexdigest()
    payload["counts"] = {
        "n": len(items),
        "labels": dict(sorted(Counter(item.label for item in items).items())),
        "speakers": dict(sorted(Counter(item.speaker for item in items).items())),
    }
    return payload


def label_prototypes(items: Iterable[HikiaItem]) -> dict[str, dict[str, float]]:
    """학습 항목의 speaker-relative 중앙값으로 compact calibration을 만든다."""
    grouped: dict[str, list[HikiaItem]] = defaultdict(list)
    for item in items:
        grouped[item.label].append(item)
    missing = set(LABELS) - set(grouped)
    if missing:
        raise ValueError(f"prototype 라벨 누락: {sorted(missing)}")
    return {
        label: {
            key: round(
                float(np.median([item.speaker_z[key] for item in grouped[label]])),
                4,
            )
            for key in FEATURE_KEYS
        }
        for label in LABELS
    }


def serializable_items(items: Iterable[HikiaItem]) -> list[dict[str, Any]]:
    return [asdict(item) for item in items]
