"""공개 SER 모델의 네이티브 라벨 → gold 7감정 매핑 정본.

문서 대응본은 `protocol/label-mapping.md`.
매핑에 없는 소스 라벨이 런타임에 등장하면 예외를 던진다. 조용한 drop 은 금지다.
"""

from __future__ import annotations

from typing import Any

from k_manner_ser_audit.contract import LABELS, ContractError

UNMAPPED = "unmapped"

LABEL_MAPS: dict[str, dict[str, str]] = {
    "firdhokk/speech-emotion-recognition-with-openai-whisper-large-v3": {
        "angry": "anger",
        "disgust": "disgust",
        "fearful": "fear",
        "happy": "happiness",
        "neutral": "neutral",
        "sad": "sadness",
        "surprised": "surprise",
    },
    "Discidius/Speech-Emotion-Classification": {
        "ANG": "anger",
        "DIS": "disgust",
        "FEA": "fear",
        "HAP": "happiness",
        "NEU": "neutral",
        "SAD": "sadness",
        "SUR": "surprise",
        # calm 은 gold 의 neutral(무감정)과 별개 범주다. NEU 가 이미 있으므로 흡수하지 않는다.
        "CAL": UNMAPPED,
    },
    "Dpngtm/wav2vec2-emotion-recognition": {
        "angry": "anger",
        "disgust": "disgust",
        "fearful": "fear",
        "happy": "happiness",
        "sad": "sadness",
        "surprised": "surprise",
        # 이 모델에는 neutral 소스가 없다. calm 을 흡수시키지 않고 결손을 드러낸다.
        "calm": UNMAPPED,
    },
    "3loi/SER-Odyssey-Baseline-WavLM-Categorical": {
        "Angry": "anger",
        "Disgust": "disgust",
        "Fear": "fear",
        "Happy": "happiness",
        "Neutral": "neutral",
        "Sad": "sadness",
        "Surprise": "surprise",
        "Contempt": UNMAPPED,
    },
    "emotion2vec/emotion2vec_plus_large": {
        "生气/angry": "anger",
        "厌恶/disgusted": "disgust",
        "恐惧/fearful": "fear",
        "开心/happy": "happiness",
        "中立/neutral": "neutral",
        "难过/sad": "sadness",
        "吃惊/surprised": "surprise",
        "其他/other": UNMAPPED,
        "<unk>": UNMAPPED,
    },
}

# 주 매핑에서 채택하지 않는 변형. 최종 리포트의 민감도 분석에만 쓴다.
SENSITIVITY_VARIANTS: dict[str, dict[str, str]] = {
    "Dpngtm/wav2vec2-emotion-recognition": {"calm": "neutral"},
}


def unmapped_targets(repo_id: str) -> tuple[str, ...]:
    """대응 소스 라벨이 하나도 없는 gold 감정. 점수 0.0 이 강제된다."""
    covered = set(LABEL_MAPS[repo_id].values()) - {UNMAPPED}
    return tuple(label for label in LABELS if label not in covered)


def check_source_labels(repo_id: str, source_labels: list[str]) -> None:
    """모델 config 의 실제 라벨 집합이 매핑 테이블과 정확히 일치하는지 검증한다."""
    table = LABEL_MAPS.get(repo_id)
    if table is None:
        raise ContractError(f"{repo_id} 매핑 테이블이 없다")
    missing = [label for label in source_labels if label not in table]
    if missing:
        raise ContractError(f"{repo_id} 매핑에 없는 소스 라벨: {missing}")
    extra = [label for label in table if label not in source_labels]
    if extra:
        raise ContractError(f"{repo_id} 매핑에만 있고 모델에 없는 라벨: {extra}")
    unknown = {v for v in table.values()} - set(LABELS) - {UNMAPPED}
    if unknown:
        raise ContractError(f"{repo_id} 매핑 대상이 7감정도 unmapped 도 아님: {sorted(unknown)}")


def project(
    repo_id: str,
    probabilities: dict[str, float],
    variant: dict[str, str] | None = None,
) -> tuple[dict[str, float], float]:
    """네이티브 확률 → 7감정 점수. 재정규화하지 않는다.

    반환값은 (7감정 점수, unmapped 확률 질량).
    """
    table = dict(LABEL_MAPS[repo_id])
    if variant:
        table.update(variant)
    check_source_labels(repo_id, list(probabilities))
    scores = dict.fromkeys(LABELS, 0.0)
    unmapped_mass = 0.0
    for source, probability in probabilities.items():
        target = table[source]
        if target == UNMAPPED:
            unmapped_mass += float(probability)
        else:
            scores[target] += float(probability)
    return scores, unmapped_mass


def coverage(repo_id: str) -> dict[str, Any]:
    table = LABEL_MAPS[repo_id]
    return {
        "repo_id": repo_id,
        "source_labels": len(table),
        "mapped_emotions": sorted(set(table.values()) - {UNMAPPED}),
        "unmapped_source_labels": sorted(k for k, v in table.items() if v == UNMAPPED),
        "unmapped_targets": list(unmapped_targets(repo_id)),
        "coverage": f"{len(set(table.values()) - {UNMAPPED})}/{len(LABELS)}",
    }
