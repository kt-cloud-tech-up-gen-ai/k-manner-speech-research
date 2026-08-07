"""T2 AC 검증: audit-1k manifest 의 크기·커버리지·결정성·fold 소속."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from k_manner_ser_audit import build_manifest
from k_manner_ser_audit.contract import (
    FOLD_MEMBERSHIPS,
    HARD_GOLD_VALUES,
    LABELS,
    POSITIVE_VOTE_THRESHOLD,
    ContractError,
    parse_hard_gold,
    single_label,
)

STUDY_ROOT = Path(__file__).resolve().parents[1]
MANIFEST = STUDY_ROOT / "artifacts" / "manifests" / "audit-1k.jsonl"
DIGEST = STUDY_ROOT / "artifacts" / "manifests" / "audit-1k.digest.json"
SOURCE = (
    STUDY_ROOT.parent / "multilabel-speech-emotion-scoring" / "artifacts" / "manifests"
)
GOLD = SOURCE / "aihub263-gold.jsonl"
FOLDS = SOURCE / "aihub263-folds.json"
AUDIO_ROOT = (
    STUDY_ROOT.parents[3] / "datasets" / "raw" / "aihub_263_conversation_emotion"
)

# `_quality_review/exclude/` 에 있는 유일한 제외 대상.
EXCLUDED_ITEM_ID = "5fb9c92bcb503578af9edeb6"


@pytest.fixture(scope="module")
def rows() -> list[dict]:
    if not MANIFEST.exists():
        pytest.skip("audit-1k.jsonl 미생성 — build_manifest 를 먼저 실행하라")
    return [json.loads(line) for line in MANIFEST.read_text(encoding="utf-8").splitlines()]


@pytest.fixture(scope="module")
def digest() -> dict:
    if not DIGEST.exists():
        pytest.skip("audit-1k.digest.json 미생성")
    return json.loads(DIGEST.read_text(encoding="utf-8"))


def test_row_count(rows: list[dict]) -> None:
    assert len(rows) == 1000
    assert len({r["item_id"] for r in rows}) == 1000


def test_required_fields(rows: list[dict]) -> None:
    for row in rows:
        assert set(row) == set(build_manifest.MANIFEST_FIELDS), row["item_id"]


def test_transcript_never_leaks(rows: list[dict]) -> None:
    """manifest 는 모델 입력의 출처다. 전사가 실리면 T4/T5 의 전송 정책이 무너진다."""
    for row in rows:
        assert "normalized_source_text" not in row


def test_min_positive_per_label(rows: list[dict]) -> None:
    for label in LABELS:
        positives = sum(
            1 for r in rows if r["vote_counts"][label] >= POSITIVE_VOTE_THRESHOLD
        )
        assert positives >= 20, f"{label} 양성 {positives}건"


def test_hard_gold_is_tristate_and_mask_consistent(rows: list[dict]) -> None:
    for row in rows:
        for label in LABELS:
            value = row["hard_gold"][label]
            assert value in HARD_GOLD_VALUES
            assert row["hard_mask"][label] is (value != "ambiguous")
            assert row["hard_positive"][label] is (value == "positive")


def test_hard_positive_matches_votes(rows: list[dict]) -> None:
    for row in rows:
        for label in LABELS:
            expected = row["vote_counts"][label] >= POSITIVE_VOTE_THRESHOLD
            assert row["hard_positive"][label] is expected


def test_fold_membership_is_complete_and_four_valued(rows: list[dict]) -> None:
    """fold 당 train/val/test 합집합은 전체가 아니다 — 4번째 값이 반드시 필요하다."""
    for row in rows:
        membership = row["fold_membership"]
        assert len(membership) == 3, row["item_id"]
        for value in membership:
            assert value in FOLD_MEMBERSHIPS, (row["item_id"], value)


def test_single_label_tie_flag(rows: list[dict]) -> None:
    priority = tuple(
        sorted(
            LABELS,
            key=lambda label: (
                -json.loads(DIGEST.read_text(encoding="utf-8"))["gold_prevalence"][label],
                label,
            ),
        )
    )
    for row in rows:
        label, tied = single_label(row["vote_counts"], priority)
        assert row["single_label"] == label, row["item_id"]
        assert row["single_label_tied"] is tied, row["item_id"]


def test_excluded_item_absent(rows: list[dict]) -> None:
    assert all(r["item_id"] != EXCLUDED_ITEM_ID for r in rows)


def test_excluded_item_absent_from_source_gold() -> None:
    """제외 신호가 gold 필드가 아니라 상류 생성 단계에 있다는 사실을 고정한다."""
    if not GOLD.exists():
        pytest.skip("gold 미존재")
    assert EXCLUDED_ITEM_ID not in GOLD.read_text(encoding="utf-8")


def test_audio_files_exist(rows: list[dict]) -> None:
    if not AUDIO_ROOT.exists():
        pytest.skip("원본 오디오 미존재(git 미포함)")
    missing = [r["item_id"] for r in rows if not (AUDIO_ROOT / r["wav_path"]).exists()]
    assert not missing, f"WAV 누락 {len(missing)}건: {missing[:3]}"


def test_deterministic_rebuild(digest: dict) -> None:
    """동일 seed 재실행 시 바이트가 같아야 한다."""
    if not GOLD.exists() or not FOLDS.exists():
        pytest.skip("소스 manifest 미존재")
    text, summary = build_manifest.build(
        GOLD, FOLDS, digest["size"], digest["seed"], digest["min_positive_per_label"]
    )
    assert hashlib.sha256(text.encode("utf-8")).hexdigest() == digest["manifest_sha256"]
    assert summary["manifest_sha256"] == digest["manifest_sha256"]
    assert text == MANIFEST.read_text(encoding="utf-8")


def test_source_manifests_untouched(digest: dict) -> None:
    """gold/folds 는 읽기 전용 — digest 에 기록된 해시와 일치해야 한다."""
    if not GOLD.exists():
        pytest.skip("소스 manifest 미존재")
    assert build_manifest.file_sha256(GOLD) == digest["source_gold_sha256"]
    assert build_manifest.file_sha256(FOLDS) == digest["source_folds_sha256"]


def test_parse_hard_gold_rejects_unknown_value() -> None:
    raw = dict.fromkeys(LABELS, "negative")
    raw["anger"] = "yes"
    with pytest.raises(ContractError):
        parse_hard_gold(raw)


def test_parse_hard_gold_rejects_mask_mismatch() -> None:
    raw = dict.fromkeys(LABELS, "negative")
    raw["anger"] = "ambiguous"
    mask = dict.fromkeys(LABELS, True)
    with pytest.raises(ContractError):
        parse_hard_gold(raw, mask)


def test_allocate_is_exact_and_capped() -> None:
    sizes = {"a": 10, "b": 3, "c": 1}
    alloc = build_manifest.allocate(sizes, 7)
    assert sum(alloc.values()) == 7
    assert all(alloc[k] <= sizes[k] for k in sizes)
