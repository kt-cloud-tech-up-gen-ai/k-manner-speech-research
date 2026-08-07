#!/usr/bin/env python3
"""AI-Hub 263 WAV를 비파괴 전수 검사하고 품질 검수 큐를 만든다.

NumPy가 필요하다. 원본 WAV는 이동하거나 수정하지 않으며, 결과 TSV/JSON과
원본을 가리키는 symlink만 생성한다.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import shutil
import wave
from collections import Counter
from pathlib import Path

import numpy as np


ROOT = Path("datasets/raw/aihub_263_conversation_emotion")
SOURCE_MANIFEST = Path("datasets/manifests/aihub_263_conversation_emotion.tsv")
QUALITY_TSV = Path("datasets/manifests/aihub_263_audio_quality.tsv")
SUMMARY_JSON = Path("datasets/manifests/aihub_263_audio_quality.summary.json")
FILTERED_TSV = Path("datasets/manifests/aihub_263_conversation_emotion.filtered.tsv")
RELAXED_TSV = Path("datasets/manifests/aihub_263_conversation_emotion.relaxed.tsv")
REVIEW_ROOT = ROOT / "_quality_review"

FRAME = 2048
HOP = 1024
EPSILON = 1e-12


def db(value: float) -> float:
    return 20.0 * math.log10(max(value, EPSILON))


def percentile(values: np.ndarray, q: float, default: float = 0.0) -> float:
    return float(np.percentile(values, q)) if values.size else default


def read_pcm16(path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path), "rb") as wav:
        if wav.getnchannels() != 1 or wav.getsampwidth() != 2:
            raise ValueError(f"unsupported WAV format: {path}")
        sample_rate = wav.getframerate()
        samples = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2")
    return samples.astype(np.float32) / 32768.0, sample_rate


def make_frames(samples: np.ndarray) -> np.ndarray:
    if samples.size < FRAME:
        samples = np.pad(samples, (0, FRAME - samples.size))
    count = 1 + (samples.size - FRAME) // HOP
    frames = np.lib.stride_tricks.as_strided(
        samples,
        shape=(count, FRAME),
        strides=(samples.strides[0] * HOP, samples.strides[0]),
        writeable=False,
    )
    # 긴 파일도 결정적으로 최대 240 frame만 분석한다.
    if count > 240:
        indices = np.linspace(0, count - 1, 240, dtype=int)
        frames = frames[indices]
    return np.asarray(frames)


def analyze(path: Path) -> dict[str, float | int | str]:
    samples, sample_rate = read_pcm16(path)
    duration = samples.size / sample_rate
    abs_samples = np.abs(samples)
    peak = float(abs_samples.max(initial=0.0))
    rms = float(np.sqrt(np.mean(samples * samples))) if samples.size else 0.0
    clipping_ratio = float(np.mean(abs_samples >= 0.999)) if samples.size else 0.0

    frames = make_frames(samples)
    frame_rms = np.sqrt(np.mean(frames * frames, axis=1) + EPSILON)
    frame_db = 20.0 * np.log10(frame_rms)
    active = frame_db >= -45.0
    active_ratio = float(active.mean())
    active_seconds = duration * active_ratio
    dynamic_db = percentile(frame_db, 90) - percentile(frame_db, 10)

    selected = frames[active]
    if selected.shape[0] == 0:
        selected = frames[np.argsort(frame_rms)[-min(8, len(frames)):]]
    if selected.shape[0] > 120:
        selected = selected[np.linspace(0, selected.shape[0] - 1, 120, dtype=int)]

    windowed = selected * np.hanning(FRAME)
    spectrum = np.fft.rfft(windowed, axis=1)
    power = np.abs(spectrum) ** 2 + EPSILON
    frequencies = np.fft.rfftfreq(FRAME, 1.0 / sample_rate)
    total = power[:, frequencies <= 8000].sum(axis=1)
    low = power[:, frequencies < 200].sum(axis=1) / total
    speech = power[:, (frequencies >= 200) & (frequencies <= 4000)].sum(axis=1) / total
    centroid = (power * frequencies).sum(axis=1) / power.sum(axis=1)
    flatness = np.exp(np.mean(np.log(power), axis=1)) / np.mean(power, axis=1)

    autocorr = np.fft.irfft(power, n=FRAME, axis=1)
    lag_min = max(1, sample_rate // 400)
    lag_max = min(FRAME - 1, sample_rate // 60)
    periodicity = autocorr[:, lag_min:lag_max + 1].max(axis=1) / np.maximum(
        autocorr[:, 0], EPSILON
    )
    voiced_ratio = float(np.mean(periodicity >= 0.30)) * active_ratio

    return {
        "duration_sec": round(duration, 6),
        "rms_dbfs": round(db(rms), 3),
        "peak_dbfs": round(db(peak), 3),
        "clipping_ratio": round(clipping_ratio, 7),
        "active_ratio": round(active_ratio, 5),
        "active_seconds": round(active_seconds, 4),
        "dynamic_db": round(dynamic_db, 3),
        "voiced_ratio": round(voiced_ratio, 5),
        "periodicity_p90": round(percentile(periodicity, 90), 5),
        "low_band_ratio": round(float(np.median(low)), 5),
        "speech_band_ratio": round(float(np.median(speech)), 5),
        "spectral_centroid_hz": round(float(np.median(centroid)), 2),
        "spectral_flatness": round(float(np.median(flatness)), 6),
    }


def classify(metrics: dict[str, float | int | str]) -> tuple[str, list[str]]:
    rms = float(metrics["rms_dbfs"])
    peak = float(metrics["peak_dbfs"])
    active = float(metrics["active_ratio"])
    active_seconds = float(metrics["active_seconds"])
    dynamic = float(metrics["dynamic_db"])
    voiced = float(metrics["voiced_ratio"])
    periodicity = float(metrics["periodicity_p90"])
    low = float(metrics["low_band_ratio"])
    speech = float(metrics["speech_band_ratio"])
    flatness = float(metrics["spectral_flatness"])
    clipping = float(metrics["clipping_ratio"])

    hard_failures: list[str] = []
    if peak < -60.0:
        hard_failures.append("digital_or_near_silence")
    if clipping >= 0.01:
        hard_failures.append("severe_clipping")

    no_periodic_voice = voiced < 0.01 and periodicity < 0.18
    steady_noise = active > 0.75 and dynamic < 5.0
    wind_dominant = low > 0.72 and speech < 0.45
    if no_periodic_voice and (steady_noise or wind_dominant) and active_seconds >= 0.5:
        hard_failures.append("high_confidence_non_speech_noise")
    if hard_failures:
        return "exclude", hard_failures

    low_quality: list[str] = []
    if rms < -48.0 and peak < -32.0:
        low_quality.append("extremely_low_level")
    elif rms < -38.0:
        low_quality.append("low_level")
    if active_seconds < 0.18:
        low_quality.append("almost_no_active_audio")
    elif active_seconds < 0.45:
        low_quality.append("little_active_audio")
    if low_quality:
        return "low_quality", low_quality

    reasons: list[str] = []
    if voiced < 0.035 and periodicity < 0.25:
        reasons.append("weak_voice_evidence")
    if low > 0.58 and speech < 0.58 and voiced < 0.10 and periodicity < 0.30:
        reasons.append("possible_wind_or_low_frequency_noise")
    if active > 0.85 and dynamic < 7.0 and voiced < 0.08:
        reasons.append("possible_steady_noise")
    if flatness > 0.45 and voiced < 0.05:
        reasons.append("possible_broadband_noise")
    if clipping >= 0.001:
        reasons.append("clipping")
    return ("review", reasons) if reasons else ("keep", [])


def replace_review_links(rows: list[dict[str, str]]) -> None:
    if REVIEW_ROOT.exists():
        shutil.rmtree(REVIEW_ROOT)
    for decision in ("exclude", "review"):
        (REVIEW_ROOT / decision).mkdir(parents=True, exist_ok=True)
    for row in rows:
        decision = row["quality_decision"]
        if decision not in {"exclude", "review"}:
            continue
        source = ROOT / row["wav_path"]
        link = REVIEW_ROOT / decision / f"{row['release']}__{row['wav_id']}.wav"
        link.symlink_to(os.path.relpath(source, link.parent))

    sample_root = REVIEW_ROOT / "low_quality_sample"
    sample_root.mkdir(parents=True, exist_ok=True)
    for release in ("release_4", "release_5", "release_5_2"):
        candidates = sorted(
            (
                row for row in rows
                if row["release"] == release and row["quality_decision"] == "low_quality"
            ),
            key=lambda row: float(row["rms_dbfs"]),
        )
        if not candidates:
            continue
        indices = np.linspace(0, len(candidates) - 1, min(20, len(candidates)), dtype=int)
        for index in indices:
            row = candidates[index]
            source = ROOT / row["wav_path"]
            link = sample_root / f"{row['release']}__{row['wav_id']}.wav"
            link.symlink_to(os.path.relpath(source, link.parent))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, help="개발용: 앞 N개만 분석")
    parser.add_argument(
        "--reuse-metrics",
        action="store_true",
        help="기존 quality TSV의 음향 지표를 재사용해 판정/목록만 다시 생성",
    )
    args = parser.parse_args()

    with SOURCE_MANIFEST.open(encoding="utf-8", newline="") as handle:
        source_rows = list(csv.DictReader(handle, delimiter="\t"))
        source_fields = list(source_rows[0]) if source_rows else []
    if args.limit:
        source_rows = source_rows[: args.limit]

    existing_by_id: dict[tuple[str, str], dict[str, str]] = {}
    if args.reuse_metrics:
        with QUALITY_TSV.open(encoding="utf-8", newline="") as handle:
            existing_by_id = {
                (row["release"], row["wav_id"]): row
                for row in csv.DictReader(handle, delimiter="\t")
            }
        if len(existing_by_id) < len(source_rows):
            raise ValueError("existing quality TSV does not cover the source manifest")

    output_rows: list[dict[str, str]] = []
    decisions = Counter()
    reasons = Counter()
    for index, source in enumerate(source_rows, 1):
        if existing_by_id:
            existing = existing_by_id[(source["release"], source["wav_id"])]
            metrics = {
                key: value
                for key, value in existing.items()
                if key not in {
                    "release", "wav_id", "wav_path", "quality_decision", "quality_reasons"
                }
            }
        else:
            metrics = analyze(ROOT / source["wav_path"])
        decision, flags = classify(metrics)
        decisions[decision] += 1
        reasons.update(flags)
        output_rows.append({
            "release": source["release"],
            "wav_id": source["wav_id"],
            "wav_path": source["wav_path"],
            "quality_decision": decision,
            "quality_reasons": "|".join(flags),
            **{key: str(value) for key, value in metrics.items()},
        })
        if index % 1000 == 0:
            print(f"analyzed {index}/{len(source_rows)}", flush=True)

    QUALITY_TSV.parent.mkdir(parents=True, exist_ok=True)
    quality_fields = list(output_rows[0]) if output_rows else []
    with QUALITY_TSV.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=quality_fields, delimiter="\t")
        writer.writeheader()
        writer.writerows(output_rows)

    if not args.limit:
        by_id = {(row["release"], row["wav_id"]): row for row in output_rows}
        filtered_fields = source_fields + ["quality_decision", "quality_reasons"]
        for output_path, accepted in (
            (FILTERED_TSV, {"keep"}),
            (RELAXED_TSV, {"keep", "review", "low_quality"}),
        ):
            with output_path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=filtered_fields, delimiter="\t")
                writer.writeheader()
                for source in source_rows:
                    quality = by_id[(source["release"], source["wav_id"])]
                    if quality["quality_decision"] not in accepted:
                        continue
                    writer.writerow({
                        **source,
                        "quality_decision": quality["quality_decision"],
                        "quality_reasons": quality["quality_reasons"],
                    })
        replace_review_links(output_rows)

    summary = {
        "files": len(output_rows),
        "decision_counts": dict(sorted(decisions.items())),
        "reason_counts": dict(sorted(reasons.items())),
        "policy": {
            "exclude": "high-confidence technical failure/non-speech; omitted from both derived manifests",
            "low_quality": "very low level or little active audio; omitted from strict filtered manifest",
            "review": "ambiguous acoustic anomaly; omitted from strict filtered manifest",
            "keep": "no heuristic quality flag",
        },
    }
    SUMMARY_JSON.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
