"""한국어 Wav2Vec2 frozen embedding의 Hi,KIA LOSO 평가."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from poc.emotion_bench.dataset import FEATURE_KEYS, LABELS, load_hikia
from poc.emotion_bench.metrics import classification_report, latency_report

TARGET_SAMPLE_RATE = 16_000


def load_mono_16k(path: str) -> np.ndarray:
    audio, sample_rate = sf.read(path, dtype="float32", always_2d=True)
    mono = audio.mean(axis=1)
    if sample_rate != TARGET_SAMPLE_RATE:
        gcd = int(np.gcd(sample_rate, TARGET_SAMPLE_RATE))
        mono = resample_poly(
            mono,
            TARGET_SAMPLE_RATE // gcd,
            sample_rate // gcd,
        ).astype(np.float32, copy=False)
    return mono


def extract_embeddings(
    items: list,
    *,
    model_id: str,
    revision: str,
    cache_dir: Path,
    device_name: str,
) -> tuple[np.ndarray, dict[str, Any]]:
    import torch
    from transformers import AutoFeatureExtractor, AutoModel

    load_started = time.perf_counter()
    extractor = AutoFeatureExtractor.from_pretrained(
        model_id,
        revision=revision,
        cache_dir=cache_dir,
    )
    model = AutoModel.from_pretrained(
        model_id,
        revision=revision,
        cache_dir=cache_dir,
        trust_remote_code=False,
    )
    device = torch.device(device_name)
    model.to(device)
    model.eval()
    cold_load_sec = time.perf_counter() - load_started

    vectors: list[np.ndarray] = []
    latencies: list[float] = []
    for item in items:
        started = time.perf_counter()
        audio = load_mono_16k(item.wav_path)
        inputs = extractor(
            audio,
            sampling_rate=TARGET_SAMPLE_RATE,
            return_tensors="pt",
        )
        inputs = {key: value.to(device) for key, value in inputs.items()}
        with torch.inference_mode():
            hidden = model(**inputs).last_hidden_state
            vector = hidden.mean(dim=1)[0].detach().cpu().numpy().astype(np.float32)
        latencies.append(time.perf_counter() - started)
        vectors.append(vector)

    revision_hash = getattr(model.config, "_commit_hash", None)
    telemetry = {
        "model_id": model_id,
        "requested_revision": revision,
        "resolved_revision": revision_hash,
        "device": str(device),
        "torch_version": torch.__version__,
        "cold_load_sec": round(cold_load_sec, 6),
        "inference_latency": latency_report(latencies),
        "embedding_dim": int(vectors[0].shape[0]),
    }
    return np.stack(vectors), telemetry


def loso_probe(items: list, embeddings: np.ndarray, *, c_value: float, seed: int) -> dict:
    predictions: dict[str, str] = {}
    speakers = sorted({item.speaker for item in items})
    for held_out in speakers:
        train_idx = [i for i, item in enumerate(items) if item.speaker != held_out]
        test_idx = [i for i, item in enumerate(items) if item.speaker == held_out]
        model = make_pipeline(
            StandardScaler(),
            LogisticRegression(
                C=c_value,
                class_weight="balanced",
                max_iter=3000,
                random_state=seed,
            ),
        )
        model.fit(
            embeddings[train_idx],
            [items[i].label for i in train_idx],
        )
        fold_pred = model.predict(embeddings[test_idx])
        predictions.update(
            {
                items[i].opaque_id: str(pred)
                for i, pred in zip(test_idx, fold_pred, strict=True)
            }
        )
    ordered_pred = [predictions[item.opaque_id] for item in items]
    return {
        "seed": seed,
        "metrics": classification_report(
            [item.label for item in items],
            ordered_pred,
            LABELS,
        ),
        "predictions": [
            {"id": item.opaque_id, "label": predictions[item.opaque_id]} for item in items
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--hikia-root", type=Path, required=True)
    parser.add_argument("--model-id", default="Kkonjeong/wav2vec2-base-korean")
    parser.add_argument("--revision", default="main")
    parser.add_argument("--cache-dir", type=Path, required=True)
    parser.add_argument("--embedding-cache", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--C", type=float, default=1.0)
    parser.add_argument("--seeds", default="41,42,43,44,45")
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--fusion-acoustics", action="store_true")
    args = parser.parse_args()

    items = load_hikia(args.hikia_root)
    args.cache_dir.mkdir(parents=True, exist_ok=True)
    args.embedding_cache.parent.mkdir(parents=True, exist_ok=True)
    if args.embedding_cache.exists():
        cached = np.load(args.embedding_cache, allow_pickle=False)
        embeddings = cached["embeddings"]
        telemetry = json.loads(str(cached["telemetry"]))
        telemetry["embedding_cache_hit"] = True
    else:
        embeddings, telemetry = extract_embeddings(
            items,
            model_id=args.model_id,
            revision=args.revision,
            cache_dir=args.cache_dir,
            device_name=args.device,
        )
        telemetry["embedding_cache_hit"] = False
        np.savez_compressed(
            args.embedding_cache,
            embeddings=embeddings,
            telemetry=json.dumps(telemetry, ensure_ascii=False),
        )

    seeds = [int(value) for value in args.seeds.split(",") if value]
    classifier_features = embeddings
    if args.fusion_acoustics:
        acoustics = np.asarray(
            [
                [item.features[key] for key in FEATURE_KEYS]
                + [item.speaker_z[key] for key in FEATURE_KEYS]
                for item in items
            ],
            dtype=np.float32,
        )
        classifier_features = np.concatenate((embeddings, acoustics), axis=1)
    runs = [
        loso_probe(items, classifier_features, c_value=args.C, seed=seed)
        for seed in seeds
    ]
    macro_f1 = [run["metrics"]["macro_f1"] for run in runs]
    accuracy = [run["metrics"]["accuracy"] for run in runs]
    result = {
        "candidate": {
            "provider": "huggingface",
            "model": args.model_id,
            "revision": telemetry.get("resolved_revision") or args.revision,
            "head": (
                "frozen-mean-pool-plus-acoustics-logreg"
                if args.fusion_acoustics
                else "frozen-mean-pool-logreg"
            ),
            "C": args.C,
        },
        "telemetry": telemetry,
        "runs": runs,
        "aggregate": {
            "n_seeds": len(runs),
            "accuracy_mean": round(float(np.mean(accuracy)), 6),
            "accuracy_std": round(float(np.std(accuracy)), 6),
            "macro_f1_mean": round(float(np.mean(macro_f1)), 6),
            "macro_f1_std": round(float(np.std(macro_f1)), 6),
        },
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({**result["candidate"], **result["aggregate"], "telemetry": telemetry}, ensure_ascii=False))


if __name__ == "__main__":
    main()
