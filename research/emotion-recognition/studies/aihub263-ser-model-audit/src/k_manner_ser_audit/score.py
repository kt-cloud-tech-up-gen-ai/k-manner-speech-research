"""채점 — 주지표(Brier/F2/mAP) + 부지표(단일라벨) + prevalence 베이스라인.

정의는 `protocol/evaluation-plan.md`. 제로샷 감사이므로 임계값 탐색을 하지 않고 τ=0.5 로 고정한다.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np

from k_manner_ser_audit.contract import LABELS

STUDY_ROOT = Path(__file__).resolve().parents[2]


def load_manifest(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def gold_arrays(rows: list[dict[str, Any]]) -> dict[str, np.ndarray]:
    return {
        "soft": np.array([[r["human_mean"][e] for e in LABELS] for r in rows], dtype=float),
        "positive": np.array([[r["hard_positive"][e] for e in LABELS] for r in rows], dtype=bool),
        "mask": np.array([[r["hard_mask"][e] for e in LABELS] for r in rows], dtype=bool),
        "single": np.array([r["single_label"] for r in rows]),
    }


def class_macro_brier(scores: np.ndarray, soft: np.ndarray) -> tuple[float, dict[str, float]]:
    """감정별 평균제곱오차의 macro 평균. mask 를 적용하지 않는다."""
    per = ((scores - soft) ** 2).mean(axis=0)
    return float(per.mean()), {e: float(v) for e, v in zip(LABELS, per, strict=True)}


def _fbeta(tp: float, fp: float, fn: float, beta: float) -> float:
    denominator = (1 + beta**2) * tp + (beta**2) * fn + fp
    return float((1 + beta**2) * tp / denominator) if denominator else 0.0


def macro_f2(
    scores: np.ndarray, positive: np.ndarray, mask: np.ndarray, threshold: float
) -> tuple[float, dict[str, float]]:
    per: dict[str, float] = {}
    for index, label in enumerate(LABELS):
        keep = mask[:, index]
        truth = positive[keep, index]
        predicted = scores[keep, index] >= threshold
        per[label] = _fbeta(
            float(np.sum(predicted & truth)),
            float(np.sum(predicted & ~truth)),
            float(np.sum(~predicted & truth)),
            beta=2.0,
        )
    return float(np.mean(list(per.values()))), per


def average_precision(truth: np.ndarray, score: np.ndarray) -> float:
    """계단식 AP (sklearn `average_precision_score` 와 동일 정의)."""
    if truth.sum() == 0:
        return float("nan")
    order = np.argsort(-score, kind="stable")
    truth = truth[order]
    tp = np.cumsum(truth)
    precision = tp / np.arange(1, len(truth) + 1)
    return float(np.sum(precision * truth) / truth.sum())


def macro_map(
    scores: np.ndarray, positive: np.ndarray, mask: np.ndarray
) -> tuple[float, dict[str, float]]:
    per: dict[str, float] = {}
    for index, label in enumerate(LABELS):
        keep = mask[:, index]
        per[label] = average_precision(
            positive[keep, index].astype(float), scores[keep, index]
        )
    values = [v for v in per.values() if not np.isnan(v)]
    return float(np.mean(values)) if values else float("nan"), per


def single_label_metrics(
    scores: np.ndarray, single: np.ndarray
) -> tuple[float, float, dict[str, float]]:
    predicted = np.array([LABELS[i] for i in scores.argmax(axis=1)])
    accuracy = float((predicted == single).mean())
    per_f1: dict[str, float] = {}
    for label in LABELS:
        tp = float(np.sum((predicted == label) & (single == label)))
        fp = float(np.sum((predicted == label) & (single != label)))
        fn = float(np.sum((predicted != label) & (single == label)))
        per_f1[label] = _fbeta(tp, fp, fn, beta=1.0)
    return accuracy, float(np.mean(list(per_f1.values()))), per_f1


def prevalence_scores(positive: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """감정별 표본 prevalence 를 모든 항목에 상수로 예측하는 베이스라인."""
    rates = []
    for index in range(len(LABELS)):
        keep = mask[:, index]
        rates.append(float(positive[keep, index].mean()) if keep.any() else 0.0)
    return np.tile(np.array(rates, dtype=float), (positive.shape[0], 1))


def evaluate(
    scores: np.ndarray, gold: dict[str, np.ndarray], threshold: float
) -> dict[str, Any]:
    brier, brier_per = class_macro_brier(scores, gold["soft"])
    f2, f2_per = macro_f2(scores, gold["positive"], gold["mask"], threshold)
    mean_ap, ap_per = macro_map(scores, gold["positive"], gold["mask"])
    accuracy, macro_f1, f1_per = single_label_metrics(scores, gold["single"])
    return {
        "class_macro_brier": brier,
        "macro_f2": f2,
        "macro_map": mean_ap,
        "single_label_accuracy": accuracy,
        "single_label_macro_f1": macro_f1,
        "per_label": {
            "brier": brier_per,
            "f2": f2_per,
            "average_precision": ap_per,
            "f1": f1_per,
        },
    }


API_ERROR_PREFIXES = ("RuntimeError: HTTP", "URLError", "TimeoutError", "ConnectionError")


def classify_failure(record: dict[str, Any]) -> str:
    """`parse_failure`(모델 성능) 와 `api_error`(우리 인프라) 를 가른다.

    계획서 T24 의 "실패도 성능의 일부" 규정은 모델의 거부·깨진 응답을 뜻한다.
    HTTP 429(크레딧 소진)나 네트워크 장애는 모델 역량과 무관하므로 같이 세면
    지표가 우리 결제 상태를 측정하게 된다.
    """
    kind = record.get("failure_kind")
    if kind:
        return kind
    message = record.get("parse_failure") or ""
    return "api_error" if message.startswith(API_ERROR_PREFIXES) else "parse_failure"


def load_predictions(
    raw_dir: Path, model: str, rows: list[dict[str, Any]], fallback: np.ndarray
) -> tuple[np.ndarray, list[str], dict[str, str], dict[str, str]]:
    """모델 예측 행렬.

    `parse_failure` 는 prevalence 로 대체해 지표에 남긴다(성능의 일부).
    `api_error` 와 결과 파일 부재도 대체하되 별도로 세어 리포트에서 분리한다.
    """
    matrix = fallback.copy()
    failures: dict[str, str] = {}
    api_errors: dict[str, str] = {}
    missing: list[str] = []
    for index, row in enumerate(rows):
        path = raw_dir / model / f"{row['item_id']}.json"
        if not path.exists():
            missing.append(row["item_id"])
            api_errors[row["item_id"]] = "missing_response_file"
            continue
        record = json.loads(path.read_text(encoding="utf-8"))
        if record.get("scores"):
            matrix[index] = [float(record["scores"][e]) for e in LABELS]
            continue
        message = record.get("parse_failure") or "unknown"
        if classify_failure(record) == "api_error":
            api_errors[row["item_id"]] = message
        else:
            failures[row["item_id"]] = message
    return matrix, missing, failures, api_errors


# 이보다 작은 서브그룹은 지표를 내지 않는다. 몇 건짜리 슬라이스에서 나온 수치가
# 전체 지표와 같은 표에 실리면 리포트가 그것을 근거로 읽히기 때문이다.
MIN_SUBGROUP_N = 30


def positives_per_label(gold: dict[str, np.ndarray]) -> dict[str, int]:
    return {
        label: int((gold["positive"][:, i] & gold["mask"][:, i]).sum())
        for i, label in enumerate(LABELS)
    }


def _subgroup_entry(
    scores: np.ndarray,
    gold: dict[str, np.ndarray],
    idx: np.ndarray,
    threshold: float,
) -> dict[str, Any]:
    subset = {k: v[idx] for k, v in gold.items()}
    positives = positives_per_label(subset)
    entry: dict[str, Any] = {"n": int(len(idx)), "n_positives": positives}
    if len(idx) < MIN_SUBGROUP_N:
        entry["skipped_small_subgroup"] = True
        return entry
    zero = [label for label, count in positives.items() if count == 0]
    if zero:
        # macro-mAP 이 해당 감정을 조용히 빼고 평균낸다. 어떤 감정이 빠졌는지 남긴다.
        entry["labels_without_positives"] = zero
    entry.update(evaluate(scores[idx], subset, threshold))
    return entry


def subgroup_metrics(
    scores: np.ndarray,
    gold: dict[str, np.ndarray],
    rows: list[dict[str, Any]],
    field: str,
    threshold: float,
) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for value in sorted({r[field] for r in rows}):
        idx = np.array([i for i, r in enumerate(rows) if r[field] == value])
        out[str(value)] = _subgroup_entry(scores, gold, idx, threshold)
    return out


def fold_subgroup_metrics(
    scores: np.ndarray,
    gold: dict[str, np.ndarray],
    rows: list[dict[str, Any]],
    threshold: float,
) -> list[dict[str, Any]]:
    out = []
    for fold in range(len(rows[0]["fold_membership"])):
        per_fold: dict[str, Any] = {}
        for value in sorted({r["fold_membership"][fold] for r in rows}):
            idx = np.array([i for i, r in enumerate(rows) if r["fold_membership"][fold] == value])
            per_fold[value] = _subgroup_entry(scores, gold, idx, threshold)
        out.append(per_fold)
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=STUDY_ROOT / "configs" / "default.yaml")
    parser.add_argument("--manifest", type=Path, default=None)
    parser.add_argument("--raw-dir", type=Path, default=None, help="두 트랙 공통 루트로 강제")
    parser.add_argument("--models", nargs="*", default=None)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--subgroups", action="store_true", help="release/quality/fold 서브집계 포함")
    args = parser.parse_args()

    import yaml

    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    manifest = args.manifest or (STUDY_ROOT / config["manifest"]["out"])
    # 트랙마다 raw 루트가 다르다. 모델 id -> 루트로 해석한다.
    gemini_root = args.raw_dir or (STUDY_ROOT / config["gemini_track"]["raw_dir"])
    openmodel_root = args.raw_dir or (STUDY_ROOT / config["openmodel_track"]["raw_dir"])
    root_of = {m: gemini_root for m in config["gemini_track"]["models"]}
    root_of.update({m["repo_id"]: openmodel_root for m in config["openmodel_track"]["models"]})
    threshold = float(config["evaluation"]["f2_threshold"])

    manifest = manifest.resolve()
    rows = load_manifest(manifest)
    if args.limit:
        rows = rows[: args.limit]
    gold = gold_arrays(rows)
    baseline = prevalence_scores(gold["positive"], gold["mask"])

    models = args.models or [
        *config["gemini_track"]["models"],
        *[m["repo_id"] for m in config["openmodel_track"]["models"]],
    ]

    report: dict[str, Any] = {
        "n_items": len(rows),
        "f2_threshold": threshold,
        "manifest": str(
            manifest.relative_to(STUDY_ROOT)
            if manifest.is_relative_to(STUDY_ROOT)
            else manifest
        ),
        "n_positives_per_label": positives_per_label(gold),
        "min_subgroup_n": MIN_SUBGROUP_N,
        "baseline_prevalence": {
            "scores": {e: float(baseline[0, i]) for i, e in enumerate(LABELS)},
            **evaluate(baseline, gold, threshold),
        },
        "models": {},
    }

    for model in models:
        raw_dir = root_of.get(model, gemini_root)
        if not (raw_dir / model).exists():
            continue
        scores, missing, failures, api_errors = load_predictions(raw_dir, model, rows, baseline)
        scored = len(rows) - len(api_errors)
        entry: dict[str, Any] = {
            **evaluate(scores, gold, threshold),
            "parse_failure_count": len(failures),
            "parse_failure_rate": len(failures) / len(rows),
            "parse_failure_kinds": dict(
                Counter(v.split(":")[0] for v in failures.values())
            ),
            # 인프라 장애는 모델 성능이 아니다. 분리해 세고 지표 해석에 경고를 남긴다.
            "api_error_count": len(api_errors),
            "api_error_kinds": dict(
                Counter(v.split(":")[0] for v in api_errors.values())
            ),
            "missing_response_count": len(missing),
            "scored_items": scored,
            "coverage": scored / len(rows),
            "imputed_with_prevalence": len(failures) + len(api_errors),
        }
        if api_errors:
            entry["warning"] = (
                f"{len(api_errors)}/{len(rows)}건이 API 장애로 미수집이며 prevalence 로 "
                "대체됐다. 이 모델의 지표는 베이스라인 쪽으로 끌려 있어 다른 모델과 직접 비교할 수 없다."
            )
        if args.subgroups:
            entry["by_release"] = subgroup_metrics(scores, gold, rows, "release", threshold)
            entry["by_quality"] = subgroup_metrics(scores, gold, rows, "quality_decision", threshold)
            entry["by_fold"] = fold_subgroup_metrics(scores, gold, rows, threshold)
        report["models"][model] = entry

    out = args.out or (STUDY_ROOT / "artifacts" / "results" / "metrics.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True)[:4000])


if __name__ == "__main__":
    main()
