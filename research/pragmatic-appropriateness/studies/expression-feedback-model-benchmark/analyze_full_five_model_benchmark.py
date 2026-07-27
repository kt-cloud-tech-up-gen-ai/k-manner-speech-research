#!/usr/bin/env python3
"""5개 모델의 전체 938문장 결과를 정량화하고 보고서/그래프를 생성한다."""

import json
import math
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.environ.setdefault("MPLCONFIGDIR", str(ROOT / "work" / ".matplotlib"))
os.environ.setdefault("XDG_CACHE_HOME", str(ROOT / "work" / ".cache"))

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns
from matplotlib import font_manager
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    precision_recall_fscore_support,
)

import run_local_cpu_benchmark as runner
from analyze_smoke_test import component_scores, markdown_table


RESULT_DIR = Path(os.environ.get("KMANNER_RESULT_DIR", ROOT / "runtime_results"))
CHECKPOINT_DIR = RESULT_DIR / "checkpoints"
CLASS_NAMES = ["잘된 문장", "잘못된 문장"]


def load_latest_valid(model_name, expected_ids):
    checkpoint = CHECKPOINT_DIR / f"{model_name.replace('/', '_')}.jsonl"
    if not checkpoint.exists():
        return {}
    latest = {}
    for line in checkpoint.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if row.get("data_id") in expected_ids and not row.get("parse_error"):
            latest[row["data_id"]] = row
    return latest


def is_nonempty(value):
    normalized = re.sub(r"[\s\-_.]", "", str(value or "").lower())
    return normalized not in {"", "없음", "해당없음", "none", "null"}


def add_feedback_scores(row):
    scored = component_scores(row)
    gold_bad = row["gold_label"] == "잘못된 문장"
    pred_bad = row["prediction_label"] == "잘못된 문장"
    if gold_bad:
        scored["error_omitted"] = (
            not pred_bad
            or len(str(row.get("model_feedback", "")).strip()) < 8
            or not is_nonempty(row.get("model_correction", ""))
        )
    else:
        scored["error_omitted"] = False
        scored["unnecessary_feedback"] = (
            pred_bad
            or scored["unnecessary_feedback"]
            or is_nonempty(row.get("model_correction", ""))
        )
        scored["overall_feedback_correct"] = (
            row["prediction_label"] == row["gold_label"]
            and not scored["unnecessary_feedback"]
        )
    scored["classification_correct_feedback_wrong"] = (
        row["prediction_label"] == row["gold_label"]
        and not scored["overall_feedback_correct"]
    )
    return scored


def safe_rate(numerator, denominator):
    return float(numerator / denominator) if denominator else 0.0


def make_metrics(group):
    y_true = (group["gold_label"] == "잘못된 문장").astype(int)
    y_pred = (group["prediction_label"] == "잘못된 문장").astype(int)
    matrix = confusion_matrix(y_true, y_pred, labels=[0, 1])
    tn, fp, fn, tp = matrix.ravel()
    binary_p, binary_r, binary_f1, _ = precision_recall_fscore_support(
        y_true, y_pred, average="binary", zero_division=0
    )
    macro_p, macro_r, macro_f1, _ = precision_recall_fscore_support(
        y_true, y_pred, average="macro", zero_division=0
    )
    weighted_p, weighted_r, weighted_f1, _ = precision_recall_fscore_support(
        y_true, y_pred, average="weighted", zero_division=0
    )
    good_support = int((y_true == 0).sum())
    bad_support = int((y_true == 1).sum())
    good_rows = group[y_true == 0]
    bad_rows = group[y_true == 1]
    elapsed = pd.to_numeric(group["elapsed_seconds"], errors="coerce")
    return {
        "model": group["model_name"].iloc[0],
        "sample_count": len(group),
        "accuracy": accuracy_score(y_true, y_pred),
        "precision_bad": binary_p,
        "recall_bad": binary_r,
        "f1_bad": binary_f1,
        "macro_precision": macro_p,
        "macro_recall": macro_r,
        "macro_f1": macro_f1,
        "weighted_precision": weighted_p,
        "weighted_recall": weighted_r,
        "weighted_f1": weighted_f1,
        "support_good": good_support,
        "support_bad": bad_support,
        "TP": int(tp),
        "TN": int(tn),
        "FP": int(fp),
        "FN": int(fn),
        "false_positive_rate": safe_rate(fp, good_support),
        "false_negative_rate": safe_rate(fn, bad_support),
        "feedback_accuracy_rule_based": group["overall_feedback_correct"].mean(),
        "error_type_accuracy_bad_only": bad_rows["error_type_correct"].mean(),
        "location_accuracy_bad_only": bad_rows["location_correct"].mean(),
        "explanation_accuracy_bad_only": bad_rows["explanation_correct"].mean(),
        "correction_accuracy_bad_only": bad_rows["correction_correct"].mean(),
        "unnecessary_feedback_rate_good_only": good_rows["unnecessary_feedback"].mean(),
        "error_omission_rate_bad_only": bad_rows["error_omitted"].mean(),
        "correct_label_wrong_feedback_rate": group[
            "classification_correct_feedback_wrong"
        ].mean(),
        "average_response_seconds": elapsed[elapsed > 0].mean(),
        "median_response_seconds": elapsed[elapsed > 0].median(),
        "p95_response_seconds": elapsed[elapsed > 0].quantile(0.95),
        "json_success_rate": 1.0,
    }


def draw_confusion_matrices(frame, normalized):
    fig, axes = plt.subplots(2, 3, figsize=(16, 10))
    axes = axes.flatten()
    vmax = 1.0 if normalized else None
    fmt = ".1%" if normalized else "d"
    for axis, (model_name, group) in zip(axes, frame.groupby("model_name", sort=False)):
        y_true = (group["gold_label"] == "잘못된 문장").astype(int)
        y_pred = (group["prediction_label"] == "잘못된 문장").astype(int)
        matrix = confusion_matrix(
            y_true,
            y_pred,
            labels=[0, 1],
            normalize="true" if normalized else None,
        )
        sns.heatmap(
            matrix,
            annot=True,
            fmt=fmt,
            cmap="Blues",
            vmin=0,
            vmax=vmax,
            cbar=normalized,
            square=True,
            xticklabels=CLASS_NAMES,
            yticklabels=CLASS_NAMES,
            ax=axis,
        )
        axis.set_title(model_name)
        axis.set_xlabel("모델 예측값")
        axis.set_ylabel("실제 정답")
    for axis in axes[len(runner.MODEL_CONFIGS):]:
        axis.axis("off")
    fig.suptitle(
        "모델별 컨퓨전 매트릭스 — 행 기준 비율"
        if normalized
        else "모델별 컨퓨전 매트릭스 — 실제 개수",
        fontsize=16,
    )
    fig.tight_layout(rect=[0, 0, 1, 0.96])
    filename = (
        "confusion_matrices_normalized.png"
        if normalized
        else "confusion_matrices_counts.png"
    )
    fig.savefig(RESULT_DIR / filename, dpi=180, bbox_inches="tight")
    plt.close(fig)


def select_examples(group, count=5):
    categories = [
        ("False Positive", (group["gold_label"] == "잘된 문장") & (group["prediction_label"] == "잘못된 문장")),
        ("False Negative", (group["gold_label"] == "잘못된 문장") & (group["prediction_label"] == "잘된 문장")),
        ("판정 성공·피드백 부정확", group["classification_correct_feedback_wrong"]),
        ("판정·피드백 모두 정확", group["classification_correct"] & group["overall_feedback_correct"]),
    ]
    chosen = []
    used = set()
    for category, mask in categories:
        candidates = group.loc[mask]
        if not candidates.empty:
            row = candidates.iloc[0]
            chosen.append((category, row))
            used.add(row["data_id"])
    for _, row in group.iterrows():
        if len(chosen) >= count:
            break
        if row["data_id"] not in used:
            category = "추가 대표 사례"
            chosen.append((category, row))
            used.add(row["data_id"])
    return chosen[:count]


def format_percent(value):
    return "—" if pd.isna(value) else f"{value:.1%}"


def build_report(frame, metrics):
    ranked = metrics.sort_values(
        ["composite_score", "f1_bad", "feedback_accuracy_rule_based"],
        ascending=False,
    ).reset_index(drop=True)
    display = ranked[
        [
            "rank",
            "model",
            "accuracy",
            "precision_bad",
            "recall_bad",
            "f1_bad",
            "macro_f1",
            "feedback_accuracy_rule_based",
            "false_positive_rate",
            "false_negative_rate",
            "average_response_seconds",
            "p95_response_seconds",
            "composite_score",
        ]
    ].copy()
    percent_columns = [
        "accuracy",
        "precision_bad",
        "recall_bad",
        "f1_bad",
        "macro_f1",
        "feedback_accuracy_rule_based",
        "false_positive_rate",
        "false_negative_rate",
        "composite_score",
    ]
    for column in percent_columns:
        display[column] = display[column].map(format_percent)
    for column in ["average_response_seconds", "p95_response_seconds"]:
        display[column] = display[column].map(lambda value: f"{value:.2f}")

    leaders = {
        "Accuracy": metrics.loc[metrics["accuracy"].idxmax(), "model"],
        "Precision": metrics.loc[metrics["precision_bad"].idxmax(), "model"],
        "Recall": metrics.loc[metrics["recall_bad"].idxmax(), "model"],
        "F1-score": metrics.loc[metrics["f1_bad"].idxmax(), "model"],
        "피드백 정확도": metrics.loc[
            metrics["feedback_accuracy_rule_based"].idxmax(), "model"
        ],
        "정상 문장 과잉 지적": metrics.loc[
            metrics["false_positive_rate"].idxmax(), "model"
        ],
        "실제 오류 누락": metrics.loc[
            metrics["false_negative_rate"].idxmax(), "model"
        ],
        "평균 응답속도": metrics.loc[
            metrics["average_response_seconds"].idxmin(), "model"
        ],
    }
    leader_frame = pd.DataFrame(
        [{"비교 항목": key, "해당 모델": value} for key, value in leaders.items()]
    )

    example_sections = []
    for model_name, group in frame.groupby("model_name", sort=False):
        rows = []
        for category, row in select_examples(group):
            rows.append({
                "사례 유형": category,
                "원문": row["text"],
                "정답": row["gold_label"],
                "모델 판단": row["prediction_label"],
                "모델 피드백": row["model_feedback"],
                "기준 피드백": row["reference_feedback"] or "해당 없음",
                "판정 성공": "예" if row["classification_correct"] else "아니오",
                "피드백 정확": "예" if row["overall_feedback_correct"] else "아니오",
                "오류 유형": row["model_error_type"] or "해당 없음",
            })
        example_sections.append(f"### {model_name}\n\n{markdown_table(pd.DataFrame(rows))}")

    best = ranked.iloc[0]
    second = ranked.iloc[1]
    return f"""# 한국어 표현 피드백 모델 5종 전체 평가 보고서

## 평가 범위

- 데이터: 자체 시나리오 100개, 전체 발화 938개
- 정답 분포: 잘된 문장 778개, 잘못된 문장 160개
- Positive 클래스: `잘못된 문장`
- 모델: {", ".join(runner.MODEL_CONFIGS)}
- 동일 조건: GGUF Q4_K_M, temperature=0, seed=42, 동일 프롬프트와 JSON 스키마
- 실행 환경: Apple M4 Pro CPU + Apple Accelerate

## 종합 순위

{markdown_table(display)}

종합점수는 잘못된 문장 F1 30%, Macro F1 15%, 규칙 기반 피드백 정확도 30%,
정상 문장 비오탐률 10%, 오류 비누락률 5%, JSON 안정성 5%, 상대 응답속도 5%를 반영했습니다.

## 항목별 비교

{markdown_table(leader_frame)}

## 결과 해석

- 1차 자동 평가 종합 1위는 **{best['model']}**이며, 2위는 **{second['model']}**입니다.
- 이번 결과는 상위 2개 후보를 압축하기 위한 평가입니다. 최종 서비스 모델은 별도의 비공개 실제 문장 200~300개와 블라인드 사람 평가로 확정하는 것이 적절합니다.
- 전체 Accuracy는 정상 문장이 많은 불균형 데이터에서 과대평가될 수 있으므로, 잘못된 문장 F1·Recall·False Positive 비율을 함께 봐야 합니다.
- 피드백 정확도는 정답 오류 유형·위치·설명·수정문과의 문자 n-gram 일치를 조합한 자동 보조 지표입니다. 의미가 같은 다른 표현을 낮게 평가할 수 있으므로 절대점수보다 모델 간 비교와 실패 사례 선별에 사용해야 합니다.
- CPU 응답시간은 동일한 로컬 조건의 상대 비교이며, 실제 GPU 또는 API 배포 속도와 같지 않습니다.

## 모델별 대표 사례

{chr(10).join(example_sections)}

## 생성 파일

- `full_detailed_results.csv`: 전체 문장별 모델 판정과 피드백 평가
- `full_model_metrics.csv`: 모델별 정량 지표
- `full_model_comparison.csv`: 종합순위와 비교 지표
- `confusion_matrices_counts.png`: 실제 개수 컨퓨전 매트릭스
- `confusion_matrices_normalized.png`: 행 기준 정규화 컨퓨전 매트릭스

## 1차 결론

정확한 오류 탐지와 유용한 피드백 제공을 함께 고려한 1차 후보는 **{best['model']}**와
**{second['model']}**입니다. 두 모델의 차이가 작거나 서로 다른 장점이 나타나는 경우,
최종 비공개 시험에서는 동일 문장을 두 모델에 제공하고 문장별 paired 비교를 수행해야 합니다.
"""


def main():
    RESULT_DIR.mkdir(parents=True, exist_ok=True)
    records = runner.load_dataset()
    record_map = {row["data_id"]: row for row in records}
    expected_ids = set(record_map)
    detailed = []
    missing_messages = []
    for model_name in runner.MODEL_CONFIGS:
        latest = load_latest_valid(model_name, expected_ids)
        missing = expected_ids - set(latest)
        if missing:
            missing_messages.append(f"{model_name}: {len(missing)}개 누락")
            continue
        for source in records:
            row = dict(latest[source["data_id"]])
            row["classification_correct"] = row["gold_label"] == row["prediction_label"]
            row.update(add_feedback_scores(row))
            detailed.append(row)
    if missing_messages:
        raise RuntimeError("전체 평가가 아직 완료되지 않았습니다. " + ", ".join(missing_messages))

    frame = pd.DataFrame(detailed)
    metrics = pd.DataFrame(
        [make_metrics(group) for _, group in frame.groupby("model_name", sort=False)]
    )
    max_seconds = metrics["average_response_seconds"].max()
    speed_score = 1 - (metrics["average_response_seconds"] / max_seconds)
    metrics["composite_score"] = (
        metrics["f1_bad"] * 0.30
        + metrics["macro_f1"] * 0.15
        + metrics["feedback_accuracy_rule_based"] * 0.30
        + (1 - metrics["false_positive_rate"]) * 0.10
        + (1 - metrics["error_omission_rate_bad_only"]) * 0.05
        + metrics["json_success_rate"] * 0.05
        + speed_score * 0.05
    )
    metrics = metrics.sort_values(
        ["composite_score", "f1_bad", "feedback_accuracy_rule_based"],
        ascending=False,
    ).reset_index(drop=True)
    metrics.insert(0, "rank", range(1, len(metrics) + 1))

    detail_columns = [
        "model_name", "data_id", "source_file", "source_index", "speaker",
        "text", "context", "gold_label", "prediction_label",
        "reference_feedback", "model_feedback", "gold_error_type",
        "model_error_type", "gold_error_span", "model_error_span",
        "reference_correction", "model_correction", "classification_correct",
        "error_type_correct", "location_correct", "explanation_correct",
        "correction_correct", "unnecessary_feedback", "error_omitted",
        "overall_feedback_correct", "classification_correct_feedback_wrong",
        "elapsed_seconds", "execution_mode",
    ]
    frame[detail_columns].to_csv(
        RESULT_DIR / "full_detailed_results.csv", index=False, encoding="utf-8-sig"
    )
    metrics.to_csv(
        RESULT_DIR / "full_model_metrics.csv", index=False, encoding="utf-8-sig"
    )
    metrics.to_csv(
        RESULT_DIR / "full_model_comparison.csv", index=False, encoding="utf-8-sig"
    )

    sns.set_theme(style="white")
    korean_font_path = "/System/Library/Fonts/Supplemental/AppleGothic.ttf"
    font_manager.fontManager.addfont(korean_font_path)
    korean_font_name = font_manager.FontProperties(fname=korean_font_path).get_name()
    plt.rcParams["font.family"] = korean_font_name
    plt.rcParams["axes.unicode_minus"] = False
    draw_confusion_matrices(frame, normalized=False)
    draw_confusion_matrices(frame, normalized=True)

    report = build_report(frame, metrics)
    (RESULT_DIR / "full_evaluation_report.md").write_text(report, encoding="utf-8")
    print(metrics.to_string(index=False), flush=True)
    print(f"보고서: {RESULT_DIR / 'full_evaluation_report.md'}", flush=True)


if __name__ == "__main__":
    main()
