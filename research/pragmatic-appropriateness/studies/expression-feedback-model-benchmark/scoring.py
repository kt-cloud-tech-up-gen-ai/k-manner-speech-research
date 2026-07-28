"""Shared rule-based scoring for local and GPT expression-feedback tracks."""

from __future__ import annotations

import re
from typing import Any, Mapping


def normalize(text: Any) -> str:
    return re.sub(r"\s+", " ", str(text or "").strip().lower())


def ngrams(text: Any, n: int = 2) -> set[str]:
    compact = re.sub(r"[^가-힣a-z0-9]", "", normalize(text))
    if len(compact) < n:
        return {compact} if compact else set()
    return {compact[index : index + n] for index in range(len(compact) - n + 1)}


def similarity(left: Any, right: Any) -> float:
    left_ngrams, right_ngrams = ngrams(left), ngrams(right)
    if not left_ngrams or not right_ngrams:
        return 0.0
    return len(left_ngrams & right_ngrams) / len(left_ngrams | right_ngrams)


def is_nonempty(value: Any) -> bool:
    compact = re.sub(r"[\s\-_.]", "", str(value or "").lower())
    return compact not in {"", "없음", "해당없음", "none", "null"}


def feedback_scores(row: Mapping[str, Any]) -> dict[str, bool]:
    """Score one result with the same thresholds and empty-value rules."""

    gold_bad = row["gold_label"] == "잘못된 문장"
    pred_bad = row["prediction_label"] == "잘못된 문장"

    if not gold_bad:
        unnecessary = pred_bad or any(
            is_nonempty(row.get(field))
            for field in ("model_error_type", "model_error_span", "model_correction")
        )
        overall_correct = not pred_bad and not unnecessary
        return {
            "error_type_correct": True,
            "location_correct": True,
            "explanation_correct": True,
            "correction_correct": True,
            "unnecessary_feedback": unnecessary,
            "overall_feedback_correct": overall_correct,
            "error_omitted": False,
            "classification_correct_feedback_wrong": not overall_correct,
        }

    type_correct = similarity(
        row.get("gold_error_type"), row.get("model_error_type")
    ) >= 0.12
    location_correct = max(
        similarity(row.get("gold_error_span"), row.get("model_error_span")),
        similarity(row.get("gold_error_span"), row.get("model_feedback")),
    ) >= 0.10
    explanation_correct = similarity(
        row.get("reference_feedback"), row.get("model_feedback")
    ) >= 0.06
    correction_correct = similarity(
        row.get("reference_correction"), row.get("model_correction")
    ) >= 0.06
    passed = sum(
        (type_correct, location_correct, explanation_correct, correction_correct)
    )
    overall_correct = pred_bad and passed >= 2
    return {
        "error_type_correct": type_correct,
        "location_correct": location_correct,
        "explanation_correct": explanation_correct,
        "correction_correct": correction_correct,
        "unnecessary_feedback": False,
        "overall_feedback_correct": overall_correct,
        "error_omitted": (
            not pred_bad
            or len(str(row.get("model_feedback", "")).strip()) < 8
            or not is_nonempty(row.get("model_correction"))
        ),
        "classification_correct_feedback_wrong": pred_bad and not overall_correct,
    }
