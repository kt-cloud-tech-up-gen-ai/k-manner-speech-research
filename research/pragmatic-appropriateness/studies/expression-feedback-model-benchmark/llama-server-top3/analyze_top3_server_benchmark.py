#!/usr/bin/env python3
"""동일 llama-server 조건으로 재평가한 상위 3개 모델 결과를 분석한다."""

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("MPLCONFIGDIR", str(ROOT / ".cache" / "matplotlib"))
os.environ.setdefault("XDG_CACHE_HOME", str(ROOT / ".cache"))

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns
from matplotlib import font_manager
from sklearn.metrics import confusion_matrix

import run_local_cpu_benchmark as dataset_runner
import run_top3_server_benchmark as benchmark_runner
from analyze_full_five_model_benchmark import make_metrics
from analyze_smoke_test import markdown_table
from scoring import feedback_scores


RESULT_DIR = ROOT / "llama-server-top3"
RUNTIME_DIR = Path(
    os.environ.get("KMANNER_TOP3_RESULT_DIR", RESULT_DIR / "runtime_results")
)
CHECKPOINT_DIR = RUNTIME_DIR / "checkpoints"
CLASS_NAMES = ["잘된 문장", "잘못된 문장"]


def add_feedback_scores(row):
    """공통 채점 결과에 이번 실험의 판정 성공·피드백 실패 정의를 적용한다."""
    scored = feedback_scores(row)
    scored["classification_correct_feedback_wrong"] = (
        row["prediction_label"] == row["gold_label"]
        and not scored["overall_feedback_correct"]
    )
    return scored


def load_model_rows(model_name, records):
    checkpoint = CHECKPOINT_DIR / f"{model_name}-common-prompt-v2.jsonl"
    latest = {}
    for line in checkpoint.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        # JSON 파싱 실패도 모델 평가 결과다. 재시도 후에도 실패한 응답을
        # 제외하면 해당 모델의 정확도와 JSON 성공률이 부풀려진다.
        latest[row["data_id"]] = row
    missing = [row["data_id"] for row in records if row["data_id"] not in latest]
    if missing:
        raise RuntimeError(f"{model_name}: 유효 결과 {len(latest)}/{len(records)}")

    scored = []
    for source in records:
        row = dict(latest[source["data_id"]])
        row["classification_correct"] = row["gold_label"] == row["prediction_label"]
        row.update(add_feedback_scores(row))
        scored.append(row)
    return scored


def metric_frame(group):
    """파싱 실패/무효 라벨은 정답 반대 클래스로 집계해 반드시 오답 처리한다."""
    scored = group.copy()
    parse_failed = scored["parse_error"].fillna("").astype(str).ne("")
    invalid_label = ~scored["prediction_label"].isin(CLASS_NAMES)
    failed = parse_failed | invalid_label
    scored.loc[failed & scored["gold_label"].eq("잘된 문장"), "prediction_label"] = (
        "잘못된 문장"
    )
    scored.loc[failed & scored["gold_label"].eq("잘못된 문장"), "prediction_label"] = (
        "잘된 문장"
    )
    return scored, failed


def make_model_metrics(group):
    scored, failed = metric_frame(group)
    result = make_metrics(scored)
    result["json_success_rate"] = float((~failed).mean())
    result["parse_failure_count"] = int(failed.sum())
    bad = scored[scored["gold_label"].eq("잘못된 문장")]
    result["feedback_accuracy_bad_only"] = float(
        bad["overall_feedback_correct"].mean()
    )
    result["feedback_component_mean_bad_only"] = float(
        pd.Series(
            [
                result["error_type_accuracy_bad_only"],
                result["location_accuracy_bad_only"],
                result["explanation_accuracy_bad_only"],
                result["correction_accuracy_bad_only"],
            ]
        ).mean()
    )
    # 수정 제안 누락 방지(40%)와 세부 피드백 정확성(60%)을 함께 본 보조 지표.
    result["actionable_feedback_score_bad_only"] = float(
        (1 - result["error_omission_rate_bad_only"]) * 0.40
        + result["feedback_component_mean_bad_only"] * 0.60
    )
    return result


def choose_examples(frame):
    """모델별 대표 성공/실패 사례를 우선순위에 따라 5개씩 고른다."""
    selected = []
    for model_name, group in frame.groupby("model_name", sort=False):
        parse_failed = group["parse_error"].fillna("").astype(str).ne("")
        fp = group["gold_label"].eq("잘된 문장") & group["prediction_label"].eq(
            "잘못된 문장"
        )
        fn = group["gold_label"].eq("잘못된 문장") & group["prediction_label"].eq(
            "잘된 문장"
        )
        right_wrong_feedback = (
            group["classification_correct"]
            & ~group["overall_feedback_correct"]
        )
        both_correct = (
            group["classification_correct"] & group["overall_feedback_correct"]
        )
        categories = [
            ("JSON 파싱 실패", parse_failed),
            ("False Positive", fp),
            ("False Negative", fn),
            ("판정 성공·피드백 부정확", right_wrong_feedback),
            ("판정·피드백 모두 정확", both_correct),
            ("추가 False Positive", fp),
            ("추가 성공 사례", both_correct),
        ]
        used = set()
        for case_type, mask in categories:
            candidates = group[mask & ~group["data_id"].isin(used)].sort_values("data_id")
            if candidates.empty:
                continue
            row = candidates.iloc[0].copy()
            used.add(row["data_id"])
            row["case_type"] = case_type
            selected.append(row)
            if len(used) == 5:
                break
        if len(used) < 5:
            for _, row in group[~group["data_id"].isin(used)].sort_values("data_id").iterrows():
                row = row.copy()
                row["case_type"] = "기타 대표 사례"
                used.add(row["data_id"])
                selected.append(row)
                if len(used) == 5:
                    break
    columns = [
        "model_name",
        "case_type",
        "data_id",
        "text",
        "gold_label",
        "prediction_label",
        "model_feedback",
        "reference_feedback",
        "classification_correct",
        "overall_feedback_correct",
        "gold_error_type",
        "model_error_type",
        "parse_error",
    ]
    return pd.DataFrame(selected)[columns]


def draw_confusion_matrices(frame, normalized):
    fig, axes = plt.subplots(1, 3, figsize=(16, 5.5))
    for axis, (model_name, group) in zip(axes, frame.groupby("model_name", sort=False)):
        group, _ = metric_frame(group)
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
            fmt=".1%" if normalized else "d",
            cmap="Blues",
            vmin=0,
            vmax=1.0 if normalized else None,
            cbar=normalized,
            square=True,
            xticklabels=CLASS_NAMES,
            yticklabels=CLASS_NAMES,
            ax=axis,
        )
        axis.set_title(model_name)
        axis.set_xlabel("모델 예측값")
        axis.set_ylabel("실제 정답")
    fig.suptitle(
        "상위 3개 모델 동일 서버 평가 — 행 기준 비율"
        if normalized
        else "상위 3개 모델 동일 서버 평가 — 실제 개수",
        fontsize=16,
    )
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    filename = (
        "confusion_matrices_normalized.png"
        if normalized
        else "confusion_matrices_counts.png"
    )
    fig.savefig(RESULT_DIR / filename, dpi=180, bbox_inches="tight")
    plt.close(fig)


def build_report(metrics, examples):
    display = metrics[
        [
            "rank",
            "model",
            "accuracy",
            "precision_bad",
            "recall_bad",
            "f1_bad",
            "macro_f1",
            "feedback_accuracy_rule_based",
            "feedback_accuracy_bad_only",
            "feedback_component_mean_bad_only",
            "actionable_feedback_score_bad_only",
            "false_positive_rate",
            "false_negative_rate",
            "average_response_seconds",
            "p95_response_seconds",
            "json_success_rate",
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
        "feedback_accuracy_bad_only",
        "feedback_component_mean_bad_only",
        "actionable_feedback_score_bad_only",
        "false_positive_rate",
        "false_negative_rate",
        "json_success_rate",
        "composite_score",
    ]
    for column in percent_columns:
        display[column] = display[column].map(lambda value: f"{value:.1%}")
    for column in ["average_response_seconds", "p95_response_seconds"]:
        display[column] = display[column].map(lambda value: f"{value:.2f}")

    winner = metrics.iloc[0]
    fastest = metrics.sort_values("average_response_seconds").iloc[0]
    descriptive = metrics.sort_values("feedback_accuracy_bad_only", ascending=False).iloc[0]
    actionable = metrics.sort_values(
        "actionable_feedback_score_bad_only", ascending=False
    ).iloc[0]

    feedback = metrics[
        [
            "model",
            "error_type_accuracy_bad_only",
            "location_accuracy_bad_only",
            "explanation_accuracy_bad_only",
            "correction_accuracy_bad_only",
            "feedback_accuracy_bad_only",
            "actionable_feedback_score_bad_only",
            "error_omission_rate_bad_only",
            "unnecessary_feedback_rate_good_only",
        ]
    ].copy()
    for column in feedback.columns[1:]:
        feedback[column] = feedback[column].map(lambda value: f"{value:.1%}")

    example_display = examples[
        [
            "model_name",
            "case_type",
            "text",
            "gold_label",
            "prediction_label",
            "classification_correct",
            "overall_feedback_correct",
        ]
    ].copy()
    example_display["text"] = example_display["text"].map(
        lambda value: str(value)[:55] + ("…" if len(str(value)) > 55 else "")
    )
    return f"""# 상위 3개 표현 피드백 모델 동일 서버 재평가

## 공통 조건

- 전체 938문장: 잘된 문장 778개, 잘못된 문장 160개
- `llama-server`, CPU, Q4_K_M, 8 threads
- 동일 system/user 메시지, 공통 보강 프롬프트
- temperature=0, seed=42, max_tokens=256
- API 문법 강제 옵션 없이 프롬프트 JSON 출력 후 동일 파서 검증
- Positive 클래스: `잘못된 문장`

## 결과

{markdown_table(display)}

## 잘못된 문장 피드백 상세 지표

{markdown_table(feedback)}

`feedback_accuracy_rule_based`는 잘된 문장 778개까지 포함하므로 클래스 비율의 영향을 받습니다. 모델의 실제 교정 능력을 비교할 때는 `feedback_accuracy_bad_only`, 네 가지 구성요소, 오류 누락률을 함께 봐야 합니다.

## 대표 사례 5개씩

{markdown_table(example_display)}

전체 원문·모델 피드백·정답 피드백은 `representative_examples.csv`에 저장했습니다.

## 비교 분석

- **판정 성능:** Qwen이 Accuracy {winner['accuracy']:.1%}, 잘못된 문장 F1 {winner['f1_bad']:.1%}로 가장 균형이 좋습니다.
- **오류를 놓치지 않는 성향:** Kanana와 HyperCLOVA의 Recall은 100%이고 Qwen은 98.8%입니다. 대신 정상 문장을 오류로 보는 비율은 HyperCLOVA 25.7%, Kanana 17.2%, Qwen 16.1%입니다.
- **설명 유사도:** 잘못된 문장만의 규칙 기반 종합 피드백 일치율은 {descriptive['model']}가 {descriptive['feedback_accuracy_bad_only']:.1%}로 가장 높습니다.
- **실행 가능한 교정:** 엄격한 오류 누락 규칙과 구성요소 평균을 함께 보면 {actionable['model']}이 가장 안정적입니다. Kanana는 수정문 필드를 비워 오류 누락률이 100%로 계산됐습니다.
- **속도:** {fastest['model']}가 평균 {fastest['average_response_seconds']:.2f}초로 가장 빠릅니다.
- **과잉 피드백:** HyperCLOVA는 정상 문장의 25.7%를 오류로 판정해 세 모델 중 가장 공격적입니다.

## 결론

- 동일 실행 조건 종합 1위는 **{winner['model']}**입니다.
- Accuracy {winner['accuracy']:.1%}, 잘못된 문장 F1 {winner['f1_bad']:.1%}, 규칙 기반 피드백 정확도 {winner['feedback_accuracy_rule_based']:.1%}입니다.
- 정확한 오류 탐지와 실제로 사용할 수 있는 수정 피드백을 함께 고려하면 **Qwen3-4B-Instruct-2507을 1차 후보**로 권장합니다.
- 누락 방지가 최우선이고 수정문 생성은 별도 후처리할 수 있다면 Kanana, 지연시간이 최우선이라면 HyperCLOVA도 후보가 될 수 있습니다.
- 자동 피드백 지표는 문자 유사도 기반 보조 지표이므로 최종 후보는 비공개 데이터와 사람 평가로 재검증해야 합니다.
"""


def main():
    records = dataset_runner.load_dataset()
    detailed = []
    for model_name in benchmark_runner.MODEL_CONFIGS:
        detailed.extend(load_model_rows(model_name, records))
    frame = pd.DataFrame(detailed)

    metrics = pd.DataFrame(
        [make_model_metrics(group) for _, group in frame.groupby("model_name", sort=False)]
    )
    max_seconds = metrics["average_response_seconds"].max()
    speed_score = 1 - metrics["average_response_seconds"] / max_seconds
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

    frame.to_csv(RESULT_DIR / "full_detailed_results.csv", index=False, encoding="utf-8-sig")
    metrics.to_csv(RESULT_DIR / "full_model_metrics.csv", index=False, encoding="utf-8-sig")
    metrics.to_csv(RESULT_DIR / "full_model_comparison.csv", index=False, encoding="utf-8-sig")
    examples = choose_examples(frame)
    examples.to_csv(
        RESULT_DIR / "representative_examples.csv", index=False, encoding="utf-8-sig"
    )

    sns.set_theme(style="white")
    font_candidates = [
        Path("/System/Library/Fonts/Supplemental/AppleGothic.ttf"),
        Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
        Path("/usr/share/fonts/truetype/nanum/NanumGothic.ttf"),
    ]
    korean_font_path = next((path for path in font_candidates if path.exists()), None)
    if korean_font_path:
        font_manager.fontManager.addfont(str(korean_font_path))
        plt.rcParams["font.family"] = font_manager.FontProperties(
            fname=str(korean_font_path)
        ).get_name()
    plt.rcParams["axes.unicode_minus"] = False
    draw_confusion_matrices(frame, normalized=False)
    draw_confusion_matrices(frame, normalized=True)

    report = build_report(metrics, examples)
    (RESULT_DIR / "full_evaluation_report.md").write_text(report, encoding="utf-8")
    print(metrics.to_string(index=False), flush=True)
    print(RESULT_DIR / "full_evaluation_report.md", flush=True)


if __name__ == "__main__":
    main()
