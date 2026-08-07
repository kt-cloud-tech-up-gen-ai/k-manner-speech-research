"""T3 AC 검증: 선정 5개 모델의 존재·라이선스·조사표 기록."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

STUDY_ROOT = Path(__file__).resolve().parents[1]
SURVEY = STUDY_ROOT / "protocol" / "candidate-survey.md"
CONFIG = STUDY_ROOT / "configs" / "default.yaml"

# 조사 시점(2026-08-07) 실측 라이선스. 런타임 조회값이 이와 달라지면 재검토 신호다.
EXPECTED_LICENSE = {
    "firdhokk/speech-emotion-recognition-with-openai-whisper-large-v3": "apache-2.0",
    "Discidius/Speech-Emotion-Classification": "apache-2.0",
    "Dpngtm/wav2vec2-emotion-recognition": "mit",
    "3loi/SER-Odyssey-Baseline-WavLM-Categorical": "mit",
    # `other` 이지만 실제 조항(FunASR Model License v1.1)을 실사해 연구 이용 허용을 확인했다.
    "emotion2vec/emotion2vec_plus_large": "other",
}

NON_COMMERCIAL = re.compile(r"non[- ]?commercial|cc-by-nc|nc-", re.IGNORECASE)


@pytest.fixture(scope="module")
def selected() -> list[dict]:
    config = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    return config["openmodel_track"]["models"]


def test_five_models_selected(selected: list[dict]) -> None:
    assert len(selected) == 5
    assert {m["repo_id"] for m in selected} == set(EXPECTED_LICENSE)


def test_survey_lists_at_least_ten_candidates() -> None:
    body = SURVEY.read_text(encoding="utf-8")
    table = [ln for ln in body.splitlines() if ln.startswith("| ") and "huggingface.co/" in ln]
    assert len(table) >= 10, f"후보 {len(table)}개 — 최소 10개 필요"
    assert body.count("**true**") == 5


def test_survey_records_every_selected_model(selected: list[dict]) -> None:
    body = SURVEY.read_text(encoding="utf-8")
    for model in selected:
        assert model["repo_id"] in body, model["repo_id"]


def test_no_unlicensed_or_noncommercial_selection(selected: list[dict]) -> None:
    for model in selected:
        assert model["license"], f"{model['repo_id']} 라이선스 미기재"
        assert not NON_COMMERCIAL.search(model["license"]), model["repo_id"]


@pytest.mark.network
def test_model_info_resolves_and_license_matches(selected: list[dict]) -> None:
    hub = pytest.importorskip("huggingface_hub")
    api = hub.HfApi()
    for model in selected:
        info = api.model_info(model["repo_id"])
        license_field = (info.cardData or {}).get("license")
        assert license_field is not None, f"{model['repo_id']} 라이선스 필드 null"
        assert not NON_COMMERCIAL.search(str(license_field)), model["repo_id"]
        assert license_field == EXPECTED_LICENSE[model["repo_id"]], (
            f"{model['repo_id']} 라이선스가 조사 시점과 달라졌다: "
            f"{license_field} != {EXPECTED_LICENSE[model['repo_id']]}"
        )
