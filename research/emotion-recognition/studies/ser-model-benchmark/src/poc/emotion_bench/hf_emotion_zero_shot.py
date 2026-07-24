"""라벨 호환 5감정에서 한국어 SER checkpoint를 제한적으로 진단한다."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import time
from pathlib import Path

import numpy as np
import soundfile as sf

from poc.emotion_bench.metrics import classification_report, latency_report

LABEL_MAP = {
    "기쁨": "happiness",
    "당황": "surprise",
    "분노": "anger",
    "불안": "fear",
    "슬픔": "sadness",
}
LABELS = ("anger", "fear", "happiness", "sadness", "surprise")


def select_balanced_unique(
    manifest_path: Path,
    *,
    per_class: int,
    seed: int,
) -> list[dict[str, str]]:
    with manifest_path.open(encoding="utf-8", newline="") as fh:
        rows = [
            row
            for row in csv.DictReader(fh, delimiter="\t")
            if row["emotion"] in LABELS
        ]
    rows.sort(
        key=lambda row: hashlib.sha256(
            f'{seed}:{row["id"]}'.encode("utf-8")
        ).hexdigest()
    )
    selected = []
    counts = {label: 0 for label in LABELS}
    seen_text: set[str] = set()
    for row in rows:
        label = row["emotion"]
        normalized = "".join(row["text"].split())
        if counts[label] >= per_class or normalized in seen_text:
            continue
        counts[label] += 1
        seen_text.add(normalized)
        selected.append(row)
        if all(count == per_class for count in counts.values()):
            break
    if any(count != per_class for count in counts.values()):
        raise ValueError(f"균형 표본 생성 실패: {counts}")
    return selected


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--audio-root", type=Path, required=True)
    parser.add_argument("--model-id", required=True)
    parser.add_argument("--cache-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--per-class", type=int, default=20)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    import torch
    from huggingface_hub import hf_hub_download
    from transformers import (
        AutoConfig,
        AutoFeatureExtractor,
        AutoModelForAudioClassification,
        Wav2Vec2Model,
    )

    rows = select_balanced_unique(
        args.manifest, per_class=args.per_class, seed=args.seed
    )
    load_started = time.perf_counter()
    extractor = AutoFeatureExtractor.from_pretrained(
        args.model_id, cache_dir=args.cache_dir
    )
    config = AutoConfig.from_pretrained(args.model_id, cache_dir=args.cache_dir)
    architectures = set(config.architectures or [])
    if "Wav2Vec2ForSpeechClassification" in architectures:
        # 이 checkpoint는 transformers 4.22 시절의 사용자 정의 분류 헤드
        # (classifier.dense/out_proj)를 사용한다. 현재 AutoModel의
        # projector/classifier에 억지로 로드하면 헤드가 무작위 초기화된다.
        class LegacySpeechClassifier(torch.nn.Module):
            def __init__(self) -> None:
                super().__init__()
                self.config = config
                self.wav2vec2 = Wav2Vec2Model.from_pretrained(
                    args.model_id,
                    cache_dir=args.cache_dir,
                )
                self.dropout = torch.nn.Dropout(config.final_dropout)
                self.dense = torch.nn.Linear(config.hidden_size, config.hidden_size)
                self.out_proj = torch.nn.Linear(config.hidden_size, config.num_labels)

            def forward(self, **inputs):
                hidden = self.wav2vec2(**inputs).last_hidden_state.mean(dim=1)
                hidden = self.dropout(hidden)
                hidden = torch.tanh(self.dense(hidden))
                hidden = self.dropout(hidden)
                return self.out_proj(hidden)

        model = LegacySpeechClassifier()
        checkpoint_path = hf_hub_download(
            args.model_id,
            "pytorch_model.bin",
            cache_dir=args.cache_dir,
        )
        checkpoint = torch.load(
            checkpoint_path, map_location="cpu", weights_only=True
        )
        legacy_head = {
            key.removeprefix("classifier."): value
            for key, value in checkpoint.items()
            if key.startswith("classifier.")
        }
        missing, unexpected = model.load_state_dict(legacy_head, strict=False)
        missing_head = [
            name
            for name in missing
            if name.startswith(("dense.", "out_proj."))
        ]
        if missing_head or unexpected:
            raise RuntimeError(
                "legacy classification head load failed: "
                f"missing={missing_head}, unexpected={unexpected}"
            )
        legacy_head_loaded = True
    else:
        model, loading_info = AutoModelForAudioClassification.from_pretrained(
            args.model_id,
            cache_dir=args.cache_dir,
            trust_remote_code=False,
            output_loading_info=True,
        )
        missing_head = [
            name
            for name in loading_info["missing_keys"]
            if name.startswith(("classifier.", "projector."))
        ]
        if missing_head:
            raise RuntimeError(
                "classification head was randomly initialized: "
                f"{missing_head}"
            )
        legacy_head_loaded = False
    model.eval()
    cold_load_sec = time.perf_counter() - load_started
    resolved = getattr(model.config, "_commit_hash", None)

    config_labels = {int(idx): str(label) for idx, label in model.config.id2label.items()}
    unknown = set(config_labels.values()) - set(LABEL_MAP)
    if unknown:
        raise ValueError(f"예상하지 못한 model labels: {sorted(unknown)}")

    predictions = []
    latencies = []
    for row in rows:
        path = args.audio_root / row["wav_path"]
        started = time.perf_counter()
        audio, sample_rate = sf.read(path, dtype="float32", always_2d=True)
        mono = audio.mean(axis=1)
        if sample_rate != 16_000:
            raise ValueError(f"{path}: expected 16kHz, got {sample_rate}")
        inputs = extractor(mono, sampling_rate=sample_rate, return_tensors="pt")
        with torch.inference_mode():
            output = model(**inputs)
            logits = output if legacy_head_loaded else output.logits
        pred_idx = int(logits.argmax(dim=-1).item())
        predictions.append(LABEL_MAP[config_labels[pred_idx]])
        latencies.append(time.perf_counter() - started)

    gold = [row["emotion"] for row in rows]
    result = {
        "candidate": {
            "provider": "huggingface",
            "model": args.model_id,
            "revision": resolved or "main",
            "mode": "zero-shot-audio-classification",
        },
        "dataset": {
            "name": "AIHub_286",
            "scope": "single professional female actor; 5 label-compatible emotions",
            "n": len(rows),
            "per_class": args.per_class,
            "unique_transcripts": len({row["text"] for row in rows}),
            "seed": args.seed,
        },
        "metrics": classification_report(gold, predictions, LABELS),
        "latency": latency_report(latencies),
        "cold_load_sec": round(cold_load_sec, 6),
        "model_id2label": config_labels,
        "legacy_classification_head_loaded": legacy_head_loaded,
        "training_data_contamination_risk": "unknown; model card does not identify training data",
        "predictions": [
            {
                "opaque_id": "a286_" + hashlib.sha256(row["id"].encode()).hexdigest()[:12],
                "gold": row["emotion"],
                "pred": pred,
            }
            for row, pred in zip(rows, predictions, strict=True)
        ],
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({**result["candidate"], **result["metrics"], "latency": result["latency"], "cold_load_sec": result["cold_load_sec"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
