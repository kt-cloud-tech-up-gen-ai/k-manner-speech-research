"""T4/T5 공통 AC: 모델 입력에 정답·전사·식별자가 실리지 않는지 검증한다."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from k_manner_ser_audit import run_gemini_track
from k_manner_ser_audit.contract import LABELS

STUDY_ROOT = Path(__file__).resolve().parents[1]
MANIFEST = STUDY_ROOT / "artifacts" / "manifests" / "audit-1k.jsonl"

# payload 어디에도 등장해서는 안 되는 필드명·값.
FORBIDDEN_FIELDS = (
    "normalized_source_text",
    "hard_gold",
    "hard_positive",
    "hard_mask",
    "vote_counts",
    "human_mean",
    "single_label",
    "item_id",
    "wav_path",
    "release",
    "audio_sha256",
    "quality_decision",
    "fold_membership",
    "valid_raters",
)


@pytest.fixture(scope="module")
def row() -> dict:
    if not MANIFEST.exists():
        pytest.skip("audit-1k.jsonl 미생성")
    return json.loads(MANIFEST.read_text(encoding="utf-8").splitlines()[0])


def payload_text(payload: dict) -> str:
    """base64 오디오를 제외한 payload 의 텍스트 표현.

    오디오 바이트는 임의의 base64 라 어떤 짧은 문자열이든 우연히 포함할 수 있다.
    유출 검사는 오디오를 뺀 나머지에 대해 수행해야 의미가 있다.
    """
    stripped = json.loads(json.dumps(payload))
    for part in stripped["contents"][0]["parts"]:
        if "inline_data" in part:
            part["inline_data"]["data"] = "<audio>"
    return json.dumps(stripped, ensure_ascii=False)


def test_payload_carries_audio_and_labels_only(row: dict) -> None:
    payload = run_gemini_track.build_payload(b"\x00" * 16, 0.0)
    text = payload_text(payload)
    for field in FORBIDDEN_FIELDS:
        assert field not in text, f"payload 에 {field} 가 유출됐다"
    for label in LABELS:
        assert label in text, f"라벨 {label} 누락"


def test_payload_does_not_leak_row_values(row: dict) -> None:
    """실제 항목 값(전사, item_id, wav_path)이 payload 문자열에 없어야 한다."""
    payload = run_gemini_track.build_payload(b"\x00" * 16, 0.0)
    text = payload_text(payload)
    for value in (row["item_id"], row["wav_path"], row["audio_sha256"], row["release"]):
        assert value not in text
    assert row["single_label"] not in text or row["single_label"] in LABELS


def test_payload_is_audio_plus_one_text_part() -> None:
    payload = run_gemini_track.build_payload(b"\x00" * 16, 0.0)
    parts = payload["contents"][0]["parts"]
    assert len(parts) == 2
    assert set(parts[0]) == {"text"}
    assert parts[1]["inline_data"]["mime_type"] == "audio/wav"


def test_response_schema_covers_seven_labels() -> None:
    schema = run_gemini_track.RESPONSE_SCHEMA
    assert set(schema["properties"]) == set(LABELS)
    assert schema["required"] == list(LABELS)


def test_prompt_gives_no_answer_hint() -> None:
    prompt = run_gemini_track.PROMPT
    # 라벨 집합은 주되, 정답을 시사하는 단어는 없어야 한다.
    for banned in ("gold", "correct answer", "ground truth", "annotator voted", "majority"):
        assert banned not in prompt.lower()


def test_parse_scores_rejects_missing_label() -> None:
    response = {
        "candidates": [
            {"content": {"parts": [{"text": json.dumps({label: 0.1 for label in LABELS[:-1]})}]}}
        ]
    }
    with pytest.raises(ValueError, match="라벨 누락"):
        run_gemini_track.parse_scores(response)


def test_parse_scores_rejects_out_of_range() -> None:
    scores = {label: 0.1 for label in LABELS}
    scores["anger"] = 1.7
    response = {"candidates": [{"content": {"parts": [{"text": json.dumps(scores)}]}}]}
    with pytest.raises(ValueError, match="범위 밖"):
        run_gemini_track.parse_scores(response)


def test_parse_scores_accepts_valid() -> None:
    scores = {label: 0.25 for label in LABELS}
    response = {"candidates": [{"content": {"parts": [{"text": json.dumps(scores)}]}}]}
    assert run_gemini_track.parse_scores(response) == scores


def test_read_wav_rejects_non_16bit(tmp_path: Path) -> None:
    import wave

    path = tmp_path / "eight.wav"
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(1)
        handle.setframerate(16000)
        handle.writeframes(b"\x80" * 1600)
    with pytest.raises(run_gemini_track.AudioContractError, match="16-bit"):
        run_gemini_track.read_wav(path)
