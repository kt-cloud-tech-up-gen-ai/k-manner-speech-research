"""T6 AC: 합성 픽스처로 지표 정의를 고정한다.

Brier 픽스처는 `human_mean` 이 정확히 0 또는 1인 항목만 쓴다.
soft target 이 0.6 이면 "완전오답"의 제곱오차 상한이 0.36 이라 Brier=1 이 성립하지 않는다.
근거: `protocol/evaluation-plan.md` "Brier 픽스처의 상한".
"""

from __future__ import annotations

import numpy as np
import pytest

from k_manner_ser_audit import score
from k_manner_ser_audit.contract import LABELS

THRESHOLD = 0.5


def make_rows(specs: list[tuple[str, list[str]]]) -> list[dict]:
    """(single_label, 양성 감정 목록) → manifest 행. human_mean 은 0/1 극단으로 만든다."""
    rows = []
    for index, (single, positives) in enumerate(specs):
        rows.append(
            {
                "item_id": f"synthetic-{index:03d}",
                "release": "release_4",
                "quality_decision": "keep",
                "fold_membership": ["train", "train", "test"],
                "single_label": single,
                "human_mean": {e: (1.0 if e in positives else 0.0) for e in LABELS},
                "hard_positive": {e: (e in positives) for e in LABELS},
                "hard_mask": dict.fromkeys(LABELS, True),
            }
        )
    return rows


def scores_from(rows: list[dict], value_for_positive: float) -> np.ndarray:
    other = 1.0 - value_for_positive
    return np.array(
        [
            [value_for_positive if r["hard_positive"][e] else other for e in LABELS]
            for r in rows
        ],
        dtype=float,
    )


@pytest.fixture
def rows() -> list[dict]:
    return make_rows(
        [
            ("anger", ["anger"]),
            ("sadness", ["sadness"]),
            ("neutral", ["neutral"]),
            ("happiness", ["happiness", "surprise"]),
            ("fear", ["fear"]),
            ("disgust", ["disgust"]),
            ("surprise", ["surprise"]),
            ("neutral", ["neutral"]),
        ]
    )


def test_perfect_prediction_gives_zero_brier(rows: list[dict]) -> None:
    gold = score.gold_arrays(rows)
    result = score.evaluate(scores_from(rows, 1.0), gold, THRESHOLD)
    assert result["class_macro_brier"] == pytest.approx(0.0)
    assert result["macro_f2"] == pytest.approx(1.0)
    assert result["macro_map"] == pytest.approx(1.0)
    assert result["single_label_accuracy"] == pytest.approx(1.0)


def test_fully_wrong_prediction_gives_brier_one(rows: list[dict]) -> None:
    gold = score.gold_arrays(rows)
    result = score.evaluate(scores_from(rows, 0.0), gold, THRESHOLD)
    assert result["class_macro_brier"] == pytest.approx(1.0)
    assert result["macro_f2"] == pytest.approx(0.0)


def test_prevalence_baseline_matches_hand_computation(rows: list[dict]) -> None:
    gold = score.gold_arrays(rows)
    baseline = score.prevalence_scores(gold["positive"], gold["mask"])
    for index, label in enumerate(LABELS):
        expected = sum(r["hard_positive"][label] for r in rows) / len(rows)
        assert baseline[0, index] == pytest.approx(expected)
    result = score.evaluate(baseline, gold, THRESHOLD)
    # 상수 예측의 Brier 는 감정별 p(1-p) 의 macro 평균이다.
    expected_brier = float(
        np.mean([p * (1 - p) for p in baseline[0]])
    )
    assert result["class_macro_brier"] == pytest.approx(expected_brier)


def test_masked_cells_are_excluded_from_f2_and_map() -> None:
    """hard_mask == false 셀이 F2·mAP 에 들어가면 실패한다."""
    rows = make_rows([("anger", ["anger"]), ("sadness", ["sadness"])])
    # 두 번째 항목의 anger 를 ambiguous 처리하고, 그 셀에 완전히 틀린 점수를 준다.
    rows[1]["hard_mask"]["anger"] = False
    gold = score.gold_arrays(rows)

    good = scores_from(rows, 1.0)
    poisoned = good.copy()
    poisoned[1, LABELS.index("anger")] = 1.0  # masked 셀에 오답을 심는다

    masked = score.evaluate(poisoned, gold, THRESHOLD)
    clean = score.evaluate(good, gold, THRESHOLD)
    assert masked["macro_f2"] == pytest.approx(clean["macro_f2"])
    assert masked["macro_map"] == pytest.approx(clean["macro_map"])

    # 반면 Brier 는 mask 를 적용하지 않으므로 반드시 나빠져야 한다.
    assert masked["class_macro_brier"] > clean["class_macro_brier"]


def test_average_precision_matches_sklearn() -> None:
    sklearn = pytest.importorskip("sklearn.metrics")
    rng = np.random.default_rng(0)
    for _ in range(20):
        truth = rng.integers(0, 2, size=40).astype(float)
        if truth.sum() == 0:
            continue
        predicted = rng.random(40)
        assert score.average_precision(truth, predicted) == pytest.approx(
            sklearn.average_precision_score(truth, predicted)
        )


def test_f2_weights_recall_over_precision() -> None:
    """F2 는 β=2 라 recall 을 precision 보다 크게 가중한다."""
    high_recall = score._fbeta(tp=9.0, fp=9.0, fn=1.0, beta=2.0)
    high_precision = score._fbeta(tp=9.0, fp=1.0, fn=9.0, beta=2.0)
    assert high_recall > high_precision


def test_single_label_uses_argmax(rows: list[dict]) -> None:
    gold = score.gold_arrays(rows)
    scores = np.zeros((len(rows), len(LABELS)))
    scores[:, LABELS.index("sadness")] = 1.0
    accuracy, macro_f1, per_f1 = score.single_label_metrics(scores, gold["single"])
    expected = sum(1 for r in rows if r["single_label"] == "sadness") / len(rows)
    assert accuracy == pytest.approx(expected)
    assert per_f1["anger"] == pytest.approx(0.0)


def test_parse_failures_are_imputed_not_dropped(tmp_path) -> None:
    """파싱 실패 항목은 지표에서 제외되지 않고 prevalence 로 대체된다."""
    import json

    rows = make_rows([("anger", ["anger"]), ("sadness", ["sadness"]), ("neutral", ["neutral"])])
    gold = score.gold_arrays(rows)
    baseline = score.prevalence_scores(gold["positive"], gold["mask"])
    raw = tmp_path / "raw" / "m"
    raw.mkdir(parents=True)
    (raw / f"{rows[0]['item_id']}.json").write_text(
        json.dumps({"scores": {e: 1.0 if e == "anger" else 0.0 for e in LABELS}})
    )
    (raw / f"{rows[1]['item_id']}.json").write_text(
        json.dumps({"scores": None, "parse_failure": "ValueError: 라벨 누락"})
    )
    # rows[2] 는 파일 자체가 없다.

    matrix, missing, failures, api_errors = score.load_predictions(
        tmp_path / "raw", "m", rows, baseline
    )
    assert len(failures) == 1  # 모델 응답 문제
    assert len(api_errors) == 1  # 파일 부재
    assert missing == [rows[2]["item_id"]]
    assert matrix.shape == (3, len(LABELS))  # 행이 삭제되지 않는다
    assert matrix[1] == pytest.approx(baseline[1])
    assert matrix[2] == pytest.approx(baseline[2])
    assert matrix[0, LABELS.index("anger")] == pytest.approx(1.0)


def test_small_subgroups_are_skipped_not_quoted() -> None:
    """몇 건짜리 슬라이스는 지표 대신 skipped 마커를 낸다."""
    rows = make_rows([("anger", ["anger"])] * 40 + [("sadness", ["sadness"])] * 5)
    for row in rows[40:]:
        row["release"] = "release_5"
    gold = score.gold_arrays(rows)
    scores = score.prevalence_scores(gold["positive"], gold["mask"])
    out = score.subgroup_metrics(scores, gold, rows, "release", THRESHOLD)
    assert out["release_4"]["n"] == 40
    assert "class_macro_brier" in out["release_4"]
    assert out["release_5"]["n"] == 5
    assert out["release_5"]["skipped_small_subgroup"] is True
    assert "class_macro_brier" not in out["release_5"]


def test_subgroup_records_labels_without_positives() -> None:
    """양성이 0인 감정은 macro-mAP 에서 조용히 빠진다 — 어떤 감정인지 남긴다."""
    rows = make_rows([("anger", ["anger"])] * 30)
    gold = score.gold_arrays(rows)
    scores = score.prevalence_scores(gold["positive"], gold["mask"])
    out = score.subgroup_metrics(scores, gold, rows, "release", THRESHOLD)
    entry = out["release_4"]
    assert entry["n_positives"]["anger"] == 30
    assert entry["n_positives"]["sadness"] == 0
    assert set(entry["labels_without_positives"]) == set(LABELS) - {"anger"}


def test_api_errors_are_separated_from_parse_failures(tmp_path) -> None:
    """HTTP 429 는 모델 성능이 아니라 우리 인프라 장애다."""
    import json

    rows = make_rows([("anger", ["anger"]), ("sadness", ["sadness"])])
    gold = score.gold_arrays(rows)
    baseline = score.prevalence_scores(gold["positive"], gold["mask"])
    raw = tmp_path / "raw" / "m"
    raw.mkdir(parents=True)
    (raw / f"{rows[0]['item_id']}.json").write_text(
        json.dumps({"scores": None, "parse_failure": "RuntimeError: HTTP 429: credits depleted"})
    )
    (raw / f"{rows[1]['item_id']}.json").write_text(
        json.dumps({"scores": None, "parse_failure": "ValueError: 라벨 누락"})
    )
    _, _, failures, api_errors = score.load_predictions(tmp_path / "raw", "m", rows, baseline)
    assert list(api_errors) == [rows[0]["item_id"]]
    assert list(failures) == [rows[1]["item_id"]]


def test_classify_failure_prefers_explicit_kind() -> None:
    assert score.classify_failure({"failure_kind": "api_error"}) == "api_error"
    assert score.classify_failure({"failure_kind": "parse_failure"}) == "parse_failure"
    # 필드가 없던 시절 파일은 메시지로 추론한다.
    assert score.classify_failure({"parse_failure": "RuntimeError: HTTP 429: x"}) == "api_error"
    assert score.classify_failure({"parse_failure": "JSONDecodeError: x"}) == "parse_failure"
