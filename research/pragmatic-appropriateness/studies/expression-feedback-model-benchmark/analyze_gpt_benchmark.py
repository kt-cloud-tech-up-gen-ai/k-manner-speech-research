#!/usr/bin/env python3
"""Analyze GPT K-Manner checkpoints with the local benchmark's scoring rules."""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
from collections import defaultdict
from pathlib import Path
from statistics import mean, median
from typing import Any


ROOT = Path(__file__).resolve().parent
DATA_ROOT = ROOT.parent / "k_manner_benchmark_data"
GOLD_PATH = DATA_ROOT / "datasets/comparable_938/detection/gold.jsonl"
RESULT_DIR = ROOT / "results"
EXPECTED_COUNT = 938

MODELS = {
    "GPT-5.6 Sol / medium": ROOT / "checkpoints/gpt-5.6-sol_medium.jsonl",
    "GPT-5.6 Terra / medium": ROOT / "checkpoints/gpt-5.6-terra_medium.jsonl",
    "GPT-5.6 Luna / low": ROOT / "checkpoints/gpt-5.6-luna_low.jsonl",
}


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def normalize(text: Any) -> str:
    return re.sub(r"\s+", " ", str(text or "").strip().lower())


def ngrams(text: Any, n: int = 2) -> set[str]:
    compact = re.sub(r"[^가-힣a-z0-9]", "", normalize(text))
    if len(compact) < n:
        return {compact} if compact else set()
    return {compact[index : index + n] for index in range(len(compact) - n + 1)}


def similarity(left: Any, right: Any) -> float:
    a, b = ngrams(left), ngrams(right)
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def is_nonempty(value: Any) -> bool:
    compact = re.sub(r"[\s\-_.]", "", str(value or "").lower())
    return compact not in {"", "없음", "해당없음", "none", "null"}


def feedback_scores(row: dict[str, Any]) -> dict[str, bool]:
    if row["gold_label"] == "잘된 문장":
        unnecessary = bool(
            normalize(row.get("model_error_type")).strip("없음- ")
            or normalize(row.get("model_error_span")).strip("없음- ")
            or normalize(row.get("model_correction")).strip("없음- ")
        )
        return {
            "error_type_correct": True,
            "location_correct": True,
            "explanation_correct": True,
            "correction_correct": True,
            "unnecessary_feedback": unnecessary,
            "overall_feedback_correct": (
                row["prediction_label"] == row["gold_label"] and not unnecessary
            ),
            "error_omitted": False,
        }

    type_score = similarity(row.get("gold_error_type"), row.get("model_error_type"))
    location_score = max(
        similarity(row.get("gold_error_span"), row.get("model_error_span")),
        similarity(row.get("gold_error_span"), row.get("model_feedback")),
    )
    explanation_score = similarity(
        row.get("reference_feedback"), row.get("model_feedback")
    )
    correction_score = similarity(
        row.get("reference_correction"), row.get("model_correction")
    )
    components = {
        "error_type_correct": type_score >= 0.12,
        "location_correct": location_score >= 0.10,
        "explanation_correct": explanation_score >= 0.06,
        "correction_correct": correction_score >= 0.06,
        "unnecessary_feedback": False,
    }
    passed = sum(
        components[key]
        for key in (
            "error_type_correct",
            "location_correct",
            "explanation_correct",
            "correction_correct",
        )
    )
    components["overall_feedback_correct"] = (
        row["prediction_label"] == row["gold_label"] and passed >= 2
    )
    components["error_omitted"] = (
        row["prediction_label"] != "잘못된 문장"
        or len(str(row.get("model_feedback", "")).strip()) < 8
        or not is_nonempty(row.get("model_correction"))
    )
    return components


def safe_div(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator else 0.0


def f1(precision: float, recall: float) -> float:
    return safe_div(2 * precision * recall, precision + recall)


def percentile(values: list[float], fraction: float) -> float:
    if not values:
        return math.nan
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def latest_valid(path: Path) -> dict[str, dict[str, Any]]:
    latest = {}
    for row in read_jsonl(path):
        if not row.get("parse_error") and row.get("prediction_label") in {
            "잘된 문장",
            "잘못된 문장",
        }:
            latest[row["data_id"]] = row
    return latest


def metrics(model_name: str, rows: list[dict[str, Any]]) -> dict[str, Any]:
    tp = sum(r["gold_label"] == "잘못된 문장" and r["prediction_label"] == "잘못된 문장" for r in rows)
    tn = sum(r["gold_label"] == "잘된 문장" and r["prediction_label"] == "잘된 문장" for r in rows)
    fp = sum(r["gold_label"] == "잘된 문장" and r["prediction_label"] == "잘못된 문장" for r in rows)
    fn = sum(r["gold_label"] == "잘못된 문장" and r["prediction_label"] == "잘된 문장" for r in rows)
    bad_precision = safe_div(tp, tp + fp)
    bad_recall = safe_div(tp, tp + fn)
    bad_f1 = f1(bad_precision, bad_recall)
    good_precision = safe_div(tn, tn + fn)
    good_recall = safe_div(tn, tn + fp)
    good_f1 = f1(good_precision, good_recall)
    scored = [dict(row, **feedback_scores(row)) for row in rows]
    bad_rows = [row for row in scored if row["gold_label"] == "잘못된 문장"]
    good_rows = [row for row in scored if row["gold_label"] == "잘된 문장"]
    elapsed = [float(row.get("elapsed_seconds", 0)) for row in rows if float(row.get("elapsed_seconds", 0)) > 0]
    return {
        "model": model_name,
        "sample_count": len(rows),
        "completion_rate": safe_div(len(rows), EXPECTED_COUNT),
        "accuracy": safe_div(tp + tn, len(rows)),
        "precision_bad": bad_precision,
        "recall_bad": bad_recall,
        "f1_bad": bad_f1,
        "macro_f1": (bad_f1 + good_f1) / 2,
        "TP": tp,
        "TN": tn,
        "FP": fp,
        "FN": fn,
        "false_positive_rate": safe_div(fp, len(good_rows)),
        "false_negative_rate": safe_div(fn, len(bad_rows)),
        "feedback_accuracy_rule_based": safe_div(
            sum(row["overall_feedback_correct"] for row in scored), len(scored)
        ),
        "error_type_accuracy_bad_only": safe_div(
            sum(row["error_type_correct"] for row in bad_rows), len(bad_rows)
        ),
        "location_accuracy_bad_only": safe_div(
            sum(row["location_correct"] for row in bad_rows), len(bad_rows)
        ),
        "explanation_accuracy_bad_only": safe_div(
            sum(row["explanation_correct"] for row in bad_rows), len(bad_rows)
        ),
        "correction_accuracy_bad_only": safe_div(
            sum(row["correction_correct"] for row in bad_rows), len(bad_rows)
        ),
        "unnecessary_feedback_rate_good_only": safe_div(
            sum(row["unnecessary_feedback"] for row in good_rows), len(good_rows)
        ),
        "error_omission_rate_bad_only": safe_div(
            sum(row["error_omitted"] for row in bad_rows), len(bad_rows)
        ),
        "average_response_seconds": mean(elapsed) if elapsed else math.nan,
        "median_response_seconds": median(elapsed) if elapsed else math.nan,
        "p95_response_seconds": percentile(elapsed, 0.95),
        "input_tokens_total": round(sum(float(row.get("prompt_tokens", 0)) for row in rows)),
        "cached_input_tokens_total": round(sum(float(row.get("cached_prompt_tokens", 0)) for row in rows)),
        "output_tokens_total": round(sum(float(row.get("completion_tokens", 0)) for row in rows)),
    }


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def format_rate(value: Any) -> str:
    return f"{float(value):.1%}"


def report_table(rows: list[dict[str, Any]]) -> str:
    headers = ["모델", "완료", "Accuracy", "오류 Recall", "오류 F1", "Macro F1", "피드백 정확도", "평균 초/항목"]
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for row in rows:
        lines.append(
            "| "
            + " | ".join(
                [
                    str(row["model"]),
                    f"{row['sample_count']}/{EXPECTED_COUNT}",
                    format_rate(row["accuracy"]),
                    format_rate(row["recall_bad"]),
                    format_rate(row["f1_bad"]),
                    format_rate(row["macro_f1"]),
                    format_rate(row["feedback_accuracy_rule_based"]),
                    f"{row['average_response_seconds']:.3f}",
                ]
            )
            + " |"
        )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--require-complete", action="store_true")
    args = parser.parse_args()
    gold_ids = {row["item_id"] for row in read_jsonl(GOLD_PATH)}
    grouped_rows: dict[str, list[dict[str, Any]]] = defaultdict(list)
    metric_rows = []
    for model_name, path in MODELS.items():
        latest = latest_valid(path)
        selected = [row for item_id, row in latest.items() if item_id in gold_ids]
        if args.require_complete and len(selected) != EXPECTED_COUNT:
            raise RuntimeError(f"{model_name}: {len(selected)}/{EXPECTED_COUNT}")
        if selected:
            grouped_rows[model_name] = selected
            metric_rows.append(metrics(model_name, selected))

    RESULT_DIR.mkdir(parents=True, exist_ok=True)
    write_csv(RESULT_DIR / "gpt_model_metrics.csv", metric_rows)
    detailed = [row for model_name in MODELS for row in grouped_rows.get(model_name, [])]
    write_csv(RESULT_DIR / "gpt_detailed_results.csv", detailed)
    report = f"""# GPT-5.6 K-Manner Speech 평가 보고서

## 평가 범위

- 데이터: 로컬 5개 모델과 동일한 자체 시나리오 100개, 전체 938문장
- 정답 분포: 잘된 문장 778개, 잘못된 문장 160개
- 맥락: 장소, 상황, 화자·청자 관계, 기본 말투, 직전 발화
- 호출 방식: ChatGPT 로그인 기반 Codex CLI, 구조화 JSON, 순차 배치 실행

## 현재 결과

{report_table(metric_rows) if metric_rows else '아직 완료된 결과가 없습니다.'}

피드백 정확도는 로컬 5개 모델 보고서와 같은 문자 n-gram 기반 보조 규칙을 사용합니다.
최종 모델 판단에는 오류 Recall/F1, 과잉 지적률, 대표 사례의 사람 검토를 함께 사용해야 합니다.
"""
    (RESULT_DIR / "gpt_evaluation_report.md").write_text(report, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
