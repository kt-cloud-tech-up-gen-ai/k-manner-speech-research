"""Frozen WavLM mean-pooled embedding cache builder.

The model is never fine-tuned and row-level embeddings remain in the ignored private
artifact directory. A limit is available only for throughput projection; a baseline
run requires a complete cache whose item ids match every requested fold item.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from time import monotonic
from typing import Any

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

from .experiments import load_private_gold


def resample_mono_16k(samples: np.ndarray, sample_rate: int) -> np.ndarray:
    if samples.ndim != 1 or sample_rate <= 0:
        raise ValueError("frozen encoder 입력은 유효한 mono audio여야 합니다")
    if sample_rate == 16_000:
        return samples.astype(np.float32, copy=False)
    divisor = int(np.gcd(sample_rate, 16_000))
    return resample_poly(
        samples, 16_000 // divisor, sample_rate // divisor
    ).astype(np.float32, copy=False)


def extract_frozen_cache(
    private_gold_path: str | Path,
    audio_root: str | Path,
    output_path: str | Path,
    *,
    model_id: str = "microsoft/wavlm-base-plus",
    batch_size: int = 8,
    limit: int | None = None,
    encoder_depth: str = "full",
) -> dict[str, Any]:
    try:
        import torch
        from transformers import AutoFeatureExtractor, WavLMModel
    except ImportError as exc:  # pragma: no cover - training group is optional
        raise RuntimeError("uv sync --group training이 필요합니다") from exc

    rows = load_private_gold(private_gold_path)
    if encoder_depth not in {"full", "conv"}:
        raise ValueError("encoder_depth는 full 또는 conv여야 합니다")
    item_ids = sorted(rows, key=lambda item: (rows[item]["duration_sec"], item))
    if limit is not None:
        if limit < 1:
            raise ValueError("limit은 1 이상이어야 합니다")
        item_ids = item_ids[:limit]
    root = Path(audio_root)
    extractor = AutoFeatureExtractor.from_pretrained(model_id)
    model = WavLMModel.from_pretrained(model_id)
    model.eval()
    device = torch.device("mps" if torch.backends.mps.is_available() else "cpu")
    model.to(device)
    embeddings: list[np.ndarray] = []
    started = monotonic()
    for offset in range(0, len(item_ids), batch_size):
        batch_ids = item_ids[offset : offset + batch_size]
        signals = []
        for item_id in batch_ids:
            samples, sample_rate = sf.read(
                root / rows[item_id]["wav_path"], dtype="float32", always_2d=False
            )
            try:
                signals.append(resample_mono_16k(samples, sample_rate))
            except ValueError as exc:
                raise ValueError(f"{item_id}: {exc}") from exc
        encoded = extractor(
            signals,
            sampling_rate=16_000,
            padding=True,
            return_attention_mask=True,
            return_tensors="pt",
        )
        input_values = encoded.input_values.to(device)
        attention_mask = encoded.attention_mask.to(device)
        with torch.inference_mode():
            if encoder_depth == "full":
                hidden = model(
                    input_values, attention_mask=attention_mask
                ).last_hidden_state
            else:
                convolutional = model.feature_extractor(input_values).transpose(1, 2)
                hidden, _ = model.feature_projection(convolutional)
            frame_mask = model._get_feature_vector_attention_mask(
                hidden.shape[1], attention_mask
            )
            pooled = (hidden * frame_mask.unsqueeze(-1)).sum(dim=1) / frame_mask.sum(
                dim=1, keepdim=True
            )
        embeddings.extend(pooled.cpu().numpy().astype(np.float32))
        completed = min(offset + batch_size, len(item_ids))
        if completed == len(item_ids) or completed % 512 < batch_size:
            print(
                json.dumps(
                    {
                        "progress_items": completed,
                        "total_items": len(item_ids),
                        "elapsed_sec": monotonic() - started,
                    },
                    sort_keys=True,
                ),
                flush=True,
            )
    elapsed = monotonic() - started
    matrix = np.vstack(embeddings)
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        target,
        item_ids=np.asarray(item_ids),
        features=matrix,
        model_id=np.asarray(model_id),
    )
    return {
        "model_id": model_id,
        "encoder_depth": encoder_depth,
        "device": str(device),
        "n_items": len(item_ids),
        "n_features": int(matrix.shape[1]),
        "elapsed_sec": elapsed,
        "items_per_sec": len(item_ids) / elapsed,
        "complete": len(item_ids) == len(rows),
        "path": str(target),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--private-gold", type=Path, required=True)
    parser.add_argument("--audio-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--model-id", default="microsoft/wavlm-base-plus")
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--encoder-depth", choices=("full", "conv"), default="full")
    args = parser.parse_args()
    result = extract_frozen_cache(
        args.private_gold,
        args.audio_root,
        args.out,
        model_id=args.model_id,
        batch_size=args.batch_size,
        limit=args.limit,
        encoder_depth=args.encoder_depth,
    )
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
