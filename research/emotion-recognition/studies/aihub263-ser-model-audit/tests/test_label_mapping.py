"""T5 AC: 매핑 테이블이 모든 소스 라벨을 7감정 또는 unmapped 로 명시 대응하는지 검증."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from k_manner_ser_audit.contract import LABELS, ContractError
from k_manner_ser_audit.label_mapping import (
    LABEL_MAPS,
    SENSITIVITY_VARIANTS,
    UNMAPPED,
    check_source_labels,
    coverage,
    project,
    unmapped_targets,
)

STUDY_ROOT = Path(__file__).resolve().parents[1]
CONFIG = STUDY_ROOT / "configs" / "default.yaml"
DOC = STUDY_ROOT / "protocol" / "label-mapping.md"

# 조사 시점(2026-08-07)에 config.json / tokens.txt 로 실측한 네이티브 라벨 순서.
OBSERVED_SOURCE_LABELS = {
    "firdhokk/speech-emotion-recognition-with-openai-whisper-large-v3": [
        "angry", "disgust", "fearful", "happy", "neutral", "sad", "surprised",
    ],
    "Discidius/Speech-Emotion-Classification": [
        "ANG", "CAL", "DIS", "FEA", "HAP", "NEU", "SAD", "SUR",
    ],
    "Dpngtm/wav2vec2-emotion-recognition": [
        "angry", "calm", "disgust", "fearful", "happy", "sad", "surprised",
    ],
    "3loi/SER-Odyssey-Baseline-WavLM-Categorical": [
        "Angry", "Sad", "Happy", "Surprise", "Fear", "Disgust", "Contempt", "Neutral",
    ],
    "emotion2vec/emotion2vec_plus_large": [
        "生气/angry", "厌恶/disgusted", "恐惧/fearful", "开心/happy", "中立/neutral",
        "其他/other", "难过/sad", "吃惊/surprised", "<unk>",
    ],
}


def selected_repo_ids() -> list[str]:
    config = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    return [m["repo_id"] for m in config["openmodel_track"]["models"]]


def test_every_selected_model_has_a_map() -> None:
    assert set(selected_repo_ids()) == set(LABEL_MAPS)


def test_no_source_label_is_left_out() -> None:
    """모든 소스 라벨이 7감정 중 하나 또는 unmapped 로 명시 대응된다. 누락 0개."""
    for repo_id, observed in OBSERVED_SOURCE_LABELS.items():
        table = LABEL_MAPS[repo_id]
        assert set(table) == set(observed), repo_id
        for source, target in table.items():
            assert target in set(LABELS) | {UNMAPPED}, (repo_id, source, target)


def test_check_source_labels_rejects_unknown_runtime_label() -> None:
    """런타임에 매핑에 없는 라벨이 나오면 예외 — 조용한 drop 금지."""
    repo_id = "Dpngtm/wav2vec2-emotion-recognition"
    labels = [*OBSERVED_SOURCE_LABELS[repo_id], "contempt"]
    with pytest.raises(ContractError, match="매핑에 없는 소스 라벨"):
        check_source_labels(repo_id, labels)


def test_check_source_labels_rejects_missing_runtime_label() -> None:
    repo_id = "Dpngtm/wav2vec2-emotion-recognition"
    labels = OBSERVED_SOURCE_LABELS[repo_id][:-1]
    with pytest.raises(ContractError, match="매핑에만 있고"):
        check_source_labels(repo_id, labels)


def test_project_does_not_renormalise() -> None:
    repo_id = "3loi/SER-Odyssey-Baseline-WavLM-Categorical"
    probabilities = dict.fromkeys(OBSERVED_SOURCE_LABELS[repo_id], 0.125)
    scores, unmapped_mass = project(repo_id, probabilities)
    assert unmapped_mass == pytest.approx(0.125)  # Contempt
    assert sum(scores.values()) == pytest.approx(0.875)  # 1.0 으로 되돌리지 않는다
    for label in LABELS:
        assert scores[label] == pytest.approx(0.125)


def test_dpngtm_neutral_is_an_unmapped_target() -> None:
    repo_id = "Dpngtm/wav2vec2-emotion-recognition"
    assert unmapped_targets(repo_id) == ("neutral",)
    probabilities = dict.fromkeys(OBSERVED_SOURCE_LABELS[repo_id], 1 / 7)
    scores, unmapped_mass = project(repo_id, probabilities)
    assert scores["neutral"] == 0.0  # 라벨 공간 불일치이지 예측이 아니다
    assert unmapped_mass == pytest.approx(1 / 7)  # calm


def test_sensitivity_variant_maps_calm_to_neutral() -> None:
    repo_id = "Dpngtm/wav2vec2-emotion-recognition"
    probabilities = dict.fromkeys(OBSERVED_SOURCE_LABELS[repo_id], 1 / 7)
    scores, unmapped_mass = project(repo_id, probabilities, SENSITIVITY_VARIANTS[repo_id])
    assert scores["neutral"] == pytest.approx(1 / 7)
    assert unmapped_mass == pytest.approx(0.0)


def test_all_other_models_cover_seven_emotions() -> None:
    for repo_id in LABEL_MAPS:
        expected = 6 if repo_id == "Dpngtm/wav2vec2-emotion-recognition" else 7
        assert len(coverage(repo_id)["mapped_emotions"]) == expected, repo_id


def test_doc_and_code_agree() -> None:
    body = DOC.read_text(encoding="utf-8")
    for repo_id, table in LABEL_MAPS.items():
        assert repo_id in body
        for source in table:
            assert source in body, (repo_id, source)


@pytest.mark.network
def test_runtime_label_space_matches_observed() -> None:
    """모델 config 가 갱신돼 라벨 공간이 바뀌면 잡는다."""
    hub = pytest.importorskip("huggingface_hub")
    import json

    for repo_id, observed in OBSERVED_SOURCE_LABELS.items():
        if repo_id.startswith("emotion2vec/"):
            text = open(hub.hf_hub_download(repo_id, "tokens.txt"), encoding="utf-8").read()
            actual = [line for line in text.splitlines() if line.strip()]
            assert sorted(actual) == sorted(observed), repo_id
            continue
        config = json.load(open(hub.hf_hub_download(repo_id, "config.json")))
        actual = [config["id2label"][str(i)] for i in range(len(config["id2label"]))]
        assert actual == observed, repo_id
