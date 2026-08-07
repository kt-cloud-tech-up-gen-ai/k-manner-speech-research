"""AI-Hub 263에서 Gemini 직접 음성 SER와 Google STT를 분리 평가한다.

Gemini 요청에는 원시 WAV와 감정 레이블 집합만 포함한다. 전사, 파일명, 정답
레이블, 화자 속성은 보내지 않는다. STT 전사는 외부로 재전송하거나 결과 파일에
보관하지 않고, gold 전사와의 집계 CER만 산출한다.
"""

from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import json
import os
import statistics
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import wave
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


LABELS = ("angry", "disgust", "fear", "happiness", "neutral", "sadness", "surprise")
DEFAULT_MODELS = ("gemini-2.5-flash", "gemini-2.5-pro", "gemini-3.5-flash")


def load_dotenv(path: Path) -> None:
    """Load only unset NAME=value pairs; do not log secret values."""
    for raw in path.read_text(encoding="utf-8").splitlines():
        raw = raw.strip()
        if not raw or raw.startswith("#") or "=" not in raw:
            continue
        name, value = raw.split("=", 1)
        os.environ.setdefault(name.strip(), value.strip().strip('"').strip("'"))


def post_json(url: str, payload: dict[str, Any], timeout: int = 120, headers: dict[str, str] | None = None) -> tuple[dict[str, Any], float]:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", **(headers or {})},
        method="POST",
    )
    started = time.monotonic()
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read()
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")[:1200]
        raise RuntimeError(f"HTTP {error.code}: {detail}") from error
    return json.loads(body), time.monotonic() - started


def selected_items(manifest: Path, audio_root: Path, per_label: int, seed: int) -> list[dict[str, str]]:
    buckets: dict[str, list[dict[str, str]]] = defaultdict(list)
    with manifest.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            label = row["majority_emotion"]
            if label not in LABELS or row["majority_tied"].lower() != "false":
                continue
            wav = audio_root / row["wav_path"]
            if wav.exists():
                buckets[label].append(row)
    missing = [label for label in LABELS if len(buckets[label]) < per_label]
    if missing:
        raise ValueError(f"insufficient eligible audio for: {missing}")
    chosen: list[dict[str, str]] = []
    for label in LABELS:
        chosen.extend(
            sorted(
                buckets[label],
                key=lambda row: hashlib.sha256(f"{seed}:{row['wav_id']}".encode()).hexdigest(),
            )[:per_label]
        )
    return sorted(chosen, key=lambda row: row["wav_id"])


def wav_payload(path: Path) -> tuple[str, int, str]:
    with wave.open(str(path), "rb") as audio:
        if audio.getcomptype() != "NONE" or audio.getsampwidth() != 2:
            raise ValueError(f"not 16-bit PCM WAV: {path}")
        rate = audio.getframerate()
    return base64.b64encode(path.read_bytes()).decode("ascii"), rate, "audio/wav"


def gemini_ser(api_key: str, model: str, audio_b64: str, mime: str) -> tuple[str | None, float]:
    prompt = (
        "Perform Speech Emotion Recognition on the supplied Korean audio; this is not a transcription task. "
        "Classify the emotional tone directly from the speech and do not return any transcription. "
        f"Choose exactly one label from: {', '.join(LABELS)}. "
        'Return only JSON: {"label":"one allowed label"}.'
    )
    url = "https://generativelanguage.googleapis.com/v1beta/models/" + urllib.parse.quote(model) + ":generateContent?key=" + urllib.parse.quote(api_key)
    payload = {
        "contents": [{"role": "user", "parts": [{"text": prompt}, {"inlineData": {"mimeType": mime, "data": audio_b64}}]}],
        "generationConfig": {"temperature": 0, "responseMimeType": "application/json", "maxOutputTokens": 128},
    }
    response, latency = post_json(url, payload)
    try:
        text = response["candidates"][0]["content"]["parts"][0]["text"]
        label = json.loads(text).get("label")
    except (KeyError, IndexError, TypeError, json.JSONDecodeError):
        return None, latency
    return label if label in LABELS else None, latency


def google_stt(access_token: str, quota_project: str, audio_b64: str, rate: int) -> tuple[str, float]:
    # v1 recognize is intentionally a separate Speech-to-Text product call.
    url = "https://speech.googleapis.com/v1/speech:recognize"
    payload = {
        "config": {"encoding": "LINEAR16", "sampleRateHertz": rate, "languageCode": "ko-KR", "model": "latest_long", "enableAutomaticPunctuation": True},
        "audio": {"content": audio_b64},
    }
    response, latency = post_json(url, payload, headers={"Authorization": f"Bearer {access_token}", "x-goog-user-project": quota_project})
    text = " ".join(
        result.get("alternatives", [{}])[0].get("transcript", "")
        for result in response.get("results", [])
    )
    return text, latency


def levenshtein(a: str, b: str) -> int:
    previous = list(range(len(b) + 1))
    for i, left in enumerate(a, start=1):
        current = [i]
        for j, right in enumerate(b, start=1):
            current.append(min(current[-1] + 1, previous[j] + 1, previous[j - 1] + (left != right)))
        previous = current
    return previous[-1]


def normalized_korean(text: str) -> str:
    return "".join(char for char in text if char.isalnum())


def metrics(gold: list[str], predicted: list[str | None]) -> dict[str, Any]:
    correct = sum(a == b for a, b in zip(gold, predicted, strict=True))
    per_label: dict[str, dict[str, float | int]] = {}
    f1s = []
    for label in LABELS:
        tp = sum(a == label and b == label for a, b in zip(gold, predicted, strict=True))
        fp = sum(a != label and b == label for a, b in zip(gold, predicted, strict=True))
        fn = sum(a == label and b != label for a, b in zip(gold, predicted, strict=True))
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        per_label[label] = {"precision": round(precision, 4), "recall": round(recall, 4), "f1": round(f1, 4), "support": gold.count(label)}
        f1s.append(f1)
    return {"accuracy": round(correct / len(gold), 4), "macro_f1": round(statistics.mean(f1s), 4), "coverage": round(sum(x is not None for x in predicted) / len(gold), 4), "per_label": per_label}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, default=Path("datasets/manifests/aihub_263_conversation_emotion.filtered.tsv"))
    parser.add_argument("--audio-root", type=Path, default=Path("datasets/raw/aihub_263_conversation_emotion"))
    parser.add_argument("--dotenv", type=Path, default=Path(".env"))
    parser.add_argument("--per-label", type=int, default=5)
    parser.add_argument("--seed", type=int, default=20260804)
    parser.add_argument("--models", nargs="+", default=list(DEFAULT_MODELS))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    load_dotenv(args.dotenv)
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise SystemExit("GEMINI_API_KEY is required")
    items = selected_items(args.manifest, args.audio_root, args.per_label, args.seed)
    try:
        access_token = subprocess.run(
            ["gcloud", "auth", "application-default", "print-access-token"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError) as error:
        raise SystemExit("Google STT requires Application Default Credentials (run `gcloud auth application-default login`).") from error
    if not access_token:
        raise SystemExit("Google STT Application Default Credentials returned no access token")
    quota_project = os.environ.get("GOOGLE_CLOUD_PROJECT") or subprocess.run(
        ["gcloud", "config", "get-value", "project"], check=True, capture_output=True, text=True
    ).stdout.strip()
    if not quota_project or quota_project == "(unset)":
        raise SystemExit("Google STT requires GOOGLE_CLOUD_PROJECT or an active gcloud project for quota")
    gold = [row["majority_emotion"] for row in items]
    output: dict[str, Any] = {"dataset": "AIHub_263_Conversation_Emotion_Classification", "selection": {"n": len(items), "per_label": args.per_label, "seed": args.seed, "labels": dict(Counter(gold)), "quality_filter": "keep; single, non-tied majority label"}, "gemini_direct_audio_ser": {}, "google_cloud_stt": {}}
    cache: dict[str, tuple[str, int, str]] = {}
    for row in items:
        cache[row["wav_id"]] = wav_payload(args.audio_root / row["wav_path"])

    for model in args.models:
        predicted: list[str | None] = []
        latencies: list[float] = []
        errors: list[str] = []
        for row in items:
            try:
                label, latency = gemini_ser(api_key, model, *cache[row["wav_id"]][::2])
                predicted.append(label)
                latencies.append(latency)
            except Exception as error:  # preserve intention-to-treat failures
                predicted.append(None)
                errors.append(type(error).__name__)
        output["gemini_direct_audio_ser"][model] = {**metrics(gold, predicted), "latency_sec": {"mean": round(statistics.mean(latencies), 3) if latencies else None, "p50": round(statistics.median(latencies), 3) if latencies else None}, "failed_requests": len(errors), "failure_types": dict(Counter(errors)), "prompt_policy": "raw audio only; no transcript or metadata sent; asks for a single JSON label and prioritizes audible emotional tone"}

    stt_latencies: list[float] = []
    char_distance = 0
    char_total = 0
    stt_failures: list[str] = []
    for row in items:
        try:
            transcript, latency = google_stt(access_token, quota_project, cache[row["wav_id"]][0], cache[row["wav_id"]][1])
            reference = normalized_korean(row["text"])
            hypothesis = normalized_korean(transcript)
            char_distance += levenshtein(reference, hypothesis)
            char_total += len(reference)
            stt_latencies.append(latency)
        except Exception as error:
            stt_failures.append(type(error).__name__)
    output["google_cloud_stt"] = {"service": "speech.googleapis.com/v1/speech:recognize", "n": len(items), "character_error_rate": round(char_distance / char_total, 4) if char_total else None, "latency_sec": {"mean": round(statistics.mean(stt_latencies), 3) if stt_latencies else None, "p50": round(statistics.median(stt_latencies), 3) if stt_latencies else None}, "failed_requests": len(stt_failures), "failure_types": dict(Counter(stt_failures)), "transcripts_stored": False, "interpretation": "Separate ASR reference only. It cannot prove or disprove Gemini internal transcription."}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(output, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({model: result["macro_f1"] for model, result in output["gemini_direct_audio_ser"].items()} | {"stt_cer": output["google_cloud_stt"]["character_error_rate"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
