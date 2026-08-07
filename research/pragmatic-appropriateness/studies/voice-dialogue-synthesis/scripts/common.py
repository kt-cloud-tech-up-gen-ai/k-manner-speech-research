#!/usr/bin/env python3
"""공용 경로·데이터 로더. 모든 스크립트는 이 모듈을 통해 데이터셋을 읽는다."""

import csv
import os
from collections import Counter
from pathlib import Path

STUDY_ROOT = Path(__file__).resolve().parent.parent
DATASET_CSV = (
    STUDY_ROOT.parent / "expression-feedback-model-benchmark" / "evaluation_dataset.csv"
)
AUDIO_ROOT = Path(
    os.environ.get("KMANNER_AUDIO_DIR", Path.home() / "k-manner-audio")
) / "voice-dialogue-synthesis"
MASTER_DIR = AUDIO_ROOT / "master_24k"
DIALOGUE_DIR = AUDIO_ROOT / "dialogue_24k"
DERIVED_DIR = AUDIO_ROOT / "derived_16k"
CHECKPOINT_DIR = AUDIO_ROOT / "checkpoints"

VOICE_MAP_CSV = STUDY_ROOT / "speaker_voice_map.csv"
TONE_JSONL = STUDY_ROOT / "tone_instructions.jsonl"
MANIFEST_CSV = STUDY_ROOT / "manifest.csv"
TEXT_OVERRIDES_CSV = STUDY_ROOT / "text_overrides.csv"

REQUIRED_COLUMNS = [
    "data_id", "source_file", "source_index", "speaker", "text", "context",
    "gold_label", "reference_feedback", "gold_error_type", "gold_error_span",
    "reference_correction",
]
EXPECTED_ROWS = 938
EXPECTED_SCENARIOS = 100
EXPECTED_LABELS = {"잘된 문장": 778, "잘못된 문장": 160}


def load_env_file():
    """study 루트의 .env(gitignore 대상)에서 환경변수를 읽어 보충한다."""
    env_path = STUDY_ROOT / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def load_text_overrides(path=TEXT_OVERRIDES_CSV):
    """합성 대본 교정본. 공유 벤치마크 CSV를 수정하지 않고 이 study에서만 덮어쓴다."""
    if not Path(path).exists():
        return {}
    with open(path, encoding="utf-8-sig", newline="") as handle:
        return {row["data_id"]: row for row in csv.DictReader(handle)}


def load_dataset(path=DATASET_CSV, apply_overrides=True):
    if not Path(path).exists():
        raise FileNotFoundError(f"데이터셋이 없습니다: {path}")
    with open(path, encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        raise ValueError("데이터셋이 비어 있습니다.")
    missing = [c for c in REQUIRED_COLUMNS if c not in rows[0]]
    if missing:
        raise ValueError(f"필수 컬럼 누락: {missing}")
    overrides = load_text_overrides() if apply_overrides else {}
    for row in rows:
        row["source_index"] = int(row["source_index"])
        row["text_overridden"] = False
        override = overrides.pop(row["data_id"], None)
        if override is None:
            continue
        # 원문 대조 실패 = 벤치마크 CSV가 바뀐 것. 조용히 덮어쓰지 않고 중단한다.
        if override["original_text"] != row["text"]:
            raise ValueError(
                f"{row['data_id']}: 오버라이드 기준 원문이 데이터셋과 다릅니다. "
                f"text_overrides.csv를 갱신하세요."
            )
        row["text"] = override["override_text"]
        row["text_overridden"] = True
    if overrides:
        raise ValueError(f"데이터셋에 없는 오버라이드 data_id: {sorted(overrides)}")
    return rows


def validate_dataset(rows):
    """구조 검증. 실패 시 ValueError를 던진다."""
    if len(rows) != EXPECTED_ROWS:
        raise ValueError(f"행 수 불일치: {len(rows)} != {EXPECTED_ROWS}")
    scenarios = group_by_scenario(rows)
    if len(scenarios) != EXPECTED_SCENARIOS:
        raise ValueError(f"시나리오 수 불일치: {len(scenarios)} != {EXPECTED_SCENARIOS}")
    labels = Counter(row["gold_label"] for row in rows)
    if dict(labels) != EXPECTED_LABELS:
        raise ValueError(f"라벨 분포 불일치: {dict(labels)} != {EXPECTED_LABELS}")
    for source_file, turns in scenarios.items():
        speakers = {t["speaker"] for t in turns}
        if len(speakers) < 2:
            raise ValueError(f"{source_file}: 화자 수 {len(speakers)} < 2")
        indices = [t["source_index"] for t in turns]
        if indices != sorted(indices):
            raise ValueError(f"{source_file}: source_index 정렬 위반")
    return True


def group_by_scenario(rows):
    scenarios = {}
    for row in rows:
        scenarios.setdefault(row["source_file"], []).append(row)
    for turns in scenarios.values():
        turns.sort(key=lambda t: t["source_index"])
    return scenarios


def speaker_pairs(rows):
    """(source_file, speaker) 고유 쌍 — 보이스 매핑 단위."""
    return sorted({(row["source_file"], row["speaker"]) for row in rows})
