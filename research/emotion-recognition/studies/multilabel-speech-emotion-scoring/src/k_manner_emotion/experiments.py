"""prevalence·acoustic validation baseline 실행기."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from time import monotonic
from typing import Any

import numpy as np

from .audio import decode_audio
from .baselines import OneVsRestLogistic, PrevalenceBaseline
from .contract import EMOTIONS
from .metrics import macro_brier, masked_hard_metrics
from .model import FEATURE_NAMES, extract_acoustic_features
from .thresholds import select_thresholds
from .tracking import atomic_write_json


def load_private_gold(path: str | Path) -> dict[str, dict[str, Any]]:
    records: dict[str, dict[str, Any]] = {}
    with Path(path).open(encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            records[row["item_id"]] = row
    return records


def extract_feature_cache(
    private_gold_path: str | Path,
    audio_root: str | Path,
    output_path: str | Path,
) -> dict[str, Any]:
    rows = load_private_gold(private_gold_path)
    root = Path(audio_root)
    ids: list[str] = []
    features: list[np.ndarray] = []
    started = monotonic()
    for item_id in sorted(rows):
        payload = (root / rows[item_id]["wav_path"]).read_bytes()
        audio = decode_audio(payload)
        ids.append(item_id)
        features.append(extract_acoustic_features(audio.samples, audio.sample_rate))
    matrix = np.vstack(features)
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        target,
        item_ids=np.asarray(ids),
        features=matrix,
        feature_names=np.asarray(FEATURE_NAMES),
    )
    return {
        "n_items": len(ids),
        "n_features": matrix.shape[1],
        "elapsed_sec": monotonic() - started,
        "path": str(target),
    }


def _arrays(rows: dict[str, dict[str, Any]], ids: list[str] | tuple[str, ...]):
    human_mean = np.asarray([[rows[item]["human_mean"][emotion] for emotion in EMOTIONS] for item in ids])
    hard_positive = np.asarray(
        [[rows[item]["hard_gold"][emotion] == "positive" for emotion in EMOTIONS] for item in ids]
    )
    hard_mask = np.asarray([[rows[item]["hard_mask"][emotion] for emotion in EMOTIONS] for item in ids])
    return human_mean, hard_positive, hard_mask


def _score_validation(
    human_mean: np.ndarray,
    hard_positive: np.ndarray,
    hard_mask: np.ndarray,
    scores: np.ndarray,
) -> dict[str, Any]:
    thresholds = select_thresholds(hard_positive, hard_mask, scores)
    scoring_thresholds = [value if value is not None else 1.0 for value in thresholds.thresholds]
    return {
        **macro_brier(human_mean, scores),
        **masked_hard_metrics(hard_positive, hard_mask, scores, scoring_thresholds),
        "thresholds": dict(zip(EMOTIONS, thresholds.thresholds, strict=True)),
        "threshold_feasible": dict(zip(EMOTIONS, thresholds.feasible, strict=True)),
    }


def run_validation_baselines(
    private_gold_path: str | Path,
    folds_path: str | Path,
    output_path: str | Path,
    *,
    feature_cache_path: str | Path | None = None,
    frozen_feature_cache_path: str | Path | None = None,
) -> dict[str, Any]:
    rows = load_private_gold(private_gold_path)
    folds = json.loads(Path(folds_path).read_text(encoding="utf-8"))["folds"]
    feature_by_id: dict[str, np.ndarray] | None = None
    if feature_cache_path is not None:
        cache = np.load(feature_cache_path)
        if tuple(cache["feature_names"].tolist()) != FEATURE_NAMES:
            raise ValueError("acoustic feature cache contract mismatch")
        feature_by_id = dict(zip(cache["item_ids"].tolist(), cache["features"], strict=True))
    frozen_feature_by_id: dict[str, np.ndarray] | None = None
    if frozen_feature_cache_path is not None:
        frozen_cache = np.load(frozen_feature_cache_path)
        frozen_feature_by_id = dict(
            zip(
                frozen_cache["item_ids"].tolist(),
                frozen_cache["features"],
                strict=True,
            )
        )
    results = []
    for fold in folds:
        train_ids = fold["train_ids"]
        validation_ids = fold["validation_ids"]
        train_mean, train_hard, train_mask = _arrays(rows, train_ids)
        val_mean, val_hard, val_mask = _arrays(rows, validation_ids)
        prevalence = PrevalenceBaseline().fit(train_mean).predict(len(validation_ids))
        candidates: dict[str, Any] = {
            "prevalence": _score_validation(val_mean, val_hard, val_mask, prevalence)
        }
        if feature_by_id is not None:
            train_x = np.vstack([feature_by_id[item_id] for item_id in train_ids])
            val_x = np.vstack([feature_by_id[item_id] for item_id in validation_ids])
            acoustic_scores = OneVsRestLogistic(seed=42).fit(
                train_x, train_hard, train_mask
            ).predict(val_x)
            candidates["acoustic_logistic"] = _score_validation(
                val_mean, val_hard, val_mask, acoustic_scores
            )
        if frozen_feature_by_id is not None:
            train_x = np.vstack([frozen_feature_by_id[item_id] for item_id in train_ids])
            val_x = np.vstack([frozen_feature_by_id[item_id] for item_id in validation_ids])
            frozen_scores = OneVsRestLogistic(seed=42).fit(
                train_x, train_hard, train_mask
            ).predict(val_x)
            candidates["frozen_wavlm_logistic"] = _score_validation(
                val_mean, val_hard, val_mask, frozen_scores
            )
        results.append(
            {
                "held_out_release": fold["held_out_release"],
                "n_train": len(train_ids),
                "n_validation": len(validation_ids),
                "candidates": candidates,
            }
        )
    summary = {
        "evaluation_scope": "validation-only",
        "test_access_count": 0,
        "folds": results,
        "feature_cache_used": feature_cache_path is not None,
        "frozen_feature_cache_used": frozen_feature_cache_path is not None,
    }
    atomic_write_json(output_path, summary)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)
    extract = subparsers.add_parser("extract-features")
    extract.add_argument("--private-gold", type=Path, required=True)
    extract.add_argument("--audio-root", type=Path, required=True)
    extract.add_argument("--out", type=Path, required=True)
    baseline = subparsers.add_parser("run-baselines")
    baseline.add_argument("--private-gold", type=Path, required=True)
    baseline.add_argument("--folds", type=Path, required=True)
    baseline.add_argument("--feature-cache", type=Path)
    baseline.add_argument("--frozen-feature-cache", type=Path)
    baseline.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "extract-features":
        result = extract_feature_cache(args.private_gold, args.audio_root, args.out)
    else:
        result = run_validation_baselines(
            args.private_gold,
            args.folds,
            args.out,
            feature_cache_path=args.feature_cache,
            frozen_feature_cache_path=args.frozen_feature_cache,
        )
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
