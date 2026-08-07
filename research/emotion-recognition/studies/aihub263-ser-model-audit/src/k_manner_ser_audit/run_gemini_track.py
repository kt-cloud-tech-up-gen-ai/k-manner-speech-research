"""Gemini 오디오 트랙 — 원시 WAV 만 보내 7감정 점수를 받는다.

전송 정책은 `gemini-ser-audit/run_audit.py` 를 계승한다.
요청에는 **원시 WAV 와 7감정 라벨 집합만** 넣는다. 전사·파일명·item_id·정답·release 는
보내지 않는다. `tests/test_payload.py` 가 이를 assert 한다.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import time
import urllib.error
import urllib.request
import wave
from pathlib import Path
from typing import Any

from k_manner_ser_audit.contract import LABELS

STUDY_ROOT = Path(__file__).resolve().parents[2]
REPO_ROOT = STUDY_ROOT.parents[3]

ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

PROMPT = (
    "You will hear one short utterance of spontaneous conversational speech. "
    "Judge the speaker's emotion from the voice alone: prosody, intonation, tempo, "
    "voice quality and energy.\n"
    "Score EACH of the following emotions independently on a 0.0-1.0 scale, where the "
    "score is your estimate of the fraction of human listeners who would perceive that "
    "emotion in this utterance. Multiple emotions can score high at the same time, and "
    "all of them can be low. Do not normalise the scores to sum to 1.\n"
    "Emotions: " + ", ".join(LABELS) + ".\n"
    "Use at most two decimal places for every score (e.g. 0.0, 0.35, 1.0).\n"
    "Reply with JSON only."
)

RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        label: {"type": "NUMBER", "minimum": 0.0, "maximum": 1.0} for label in LABELS
    },
    "required": list(LABELS),
    "propertyOrdering": list(LABELS),
}


PROMPT_SHA = hashlib.sha256(PROMPT.encode("utf-8")).hexdigest()[:12]


class AudioContractError(ValueError):
    """WAV 가 기대한 포맷이 아니면 조용히 보내지 않는다."""


def load_dotenv(path: Path) -> None:
    """미설정 NAME=value 만 채운다. 값은 로그에 남기지 않는다."""
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        raw = raw.strip()
        if not raw or raw.startswith("#") or "=" not in raw:
            continue
        name, value = raw.split("=", 1)
        os.environ.setdefault(name.strip(), value.strip().strip('"').strip("'"))


def read_wav(path: Path) -> bytes:
    """16-bit PCM 인지 검증하고 원본 바이트를 반환한다."""
    with wave.open(str(path)) as handle:
        if handle.getsampwidth() != 2:
            raise AudioContractError(f"{path}: 16-bit PCM 이 아니다 ({handle.getsampwidth() * 8}-bit)")
        if handle.getnframes() == 0:
            raise AudioContractError(f"{path}: 프레임이 0이다")
    return path.read_bytes()


# 상한이 없으면 모델이 0.000...0 을 수만 자리 뱉는 퇴화 디코딩에 빠져 한 건에
# 65,000 토큰을 태운다(실측: gemini-3.5-flash 14건).
#
# 그렇다고 512 로 조이면 안 된다. thinking 토큰이 이 예산을 함께 먹는다.
# 실측 thoughtsTokenCount 는 ~490 이라 정답에 6~8 토큰만 남아 JSON 이 잘렸다
# (2.5-flash 801건, 3.5-flash 107건, 3.1-pro 67건이 이렇게 죽었다).
# thinkingBudget=0 은 3.6-flash·3.5-flash-lite 가 HTTP 400 으로 거부하므로
# 5개 모델 공통 조건이 될 수 없다. 사고를 남기고 상한만 넉넉히 둔다.
MAX_OUTPUT_TOKENS = 4096


def build_payload(wav_bytes: bytes, temperature: float) -> dict[str, Any]:
    """요청 body. 오디오와 라벨 집합 외의 어떤 항목 메타데이터도 넣지 않는다."""
    return {
        "contents": [
            {
                "parts": [
                    {"text": PROMPT},
                    {
                        "inline_data": {
                            "mime_type": "audio/wav",
                            "data": base64.b64encode(wav_bytes).decode("ascii"),
                        }
                    },
                ]
            }
        ],
        "generationConfig": {
            "temperature": temperature,
            "responseMimeType": "application/json",
            "responseSchema": RESPONSE_SCHEMA,
            "maxOutputTokens": MAX_OUTPUT_TOKENS,
        },
    }


def post(url: str, payload: dict[str, Any], timeout: int) -> tuple[dict[str, Any], float]:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    started = time.monotonic()
    with urllib.request.urlopen(request, timeout=timeout) as response:
        body = response.read()
    return json.loads(body), time.monotonic() - started


def parse_scores(response: dict[str, Any]) -> dict[str, float]:
    """응답에서 7감정 점수를 뽑는다. 실패하면 예외를 던진다(조용한 0 채움 금지)."""
    candidates = response.get("candidates") or []
    if not candidates:
        raise ValueError(f"candidates 없음: {json.dumps(response)[:300]}")
    parts = candidates[0].get("content", {}).get("parts") or []
    text = "".join(part.get("text", "") for part in parts).strip()
    if not text:
        finish = candidates[0].get("finishReason")
        raise ValueError(f"텍스트 없음 (finishReason={finish})")
    parsed = json.loads(text)
    scores: dict[str, float] = {}
    for label in LABELS:
        if label not in parsed:
            raise ValueError(f"라벨 누락: {label}")
        value = float(parsed[label])
        if not 0.0 <= value <= 1.0:
            raise ValueError(f"{label} 범위 밖: {value}")
        scores[label] = value
    return scores


def call_with_retry(
    model: str,
    key: str,
    payload: dict[str, Any],
    timeout: int,
    max_retries: int,
) -> tuple[dict[str, Any], float]:
    url = ENDPOINT.format(model=model) + f"?key={key}"
    last: Exception | None = None
    for attempt in range(max_retries):
        try:
            return post(url, payload, timeout)
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", errors="replace")[:400]
            last = RuntimeError(f"HTTP {error.code}: {detail}")
            if error.code not in (429, 500, 503, 504):
                raise last from error
        except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
            last = error
        time.sleep(2**attempt)
    assert last is not None
    raise last


def run_one(
    model: str,
    row: dict[str, Any],
    audio_root: Path,
    out_dir: Path,
    key: str,
    temperature: float,
    timeout: int,
    max_retries: int,
) -> dict[str, Any] | None:
    """이미 결과 파일이 있으면 None(재개). 아니면 호출하고 원본 응답을 저장한다."""
    target = out_dir / f"{row['item_id']}.json"
    if target.exists():
        return None
    payload = build_payload(read_wav(audio_root / row["wav_path"]), temperature)
    record: dict[str, Any] = {
        "model": model,
        "item_id": row["item_id"],
        "prompt_sha": PROMPT_SHA,
        "max_output_tokens": MAX_OUTPUT_TOKENS,
    }
    try:
        response, elapsed = call_with_retry(model, key, payload, timeout, max_retries)
        record["latency_sec"] = elapsed
        record["usage"] = response.get("usageMetadata")
        record["response"] = response
        try:
            record["scores"] = parse_scores(response)
            record["parse_failure"] = None
            record["failure_kind"] = None
        except (ValueError, TypeError, json.JSONDecodeError) as error:
            # 모델이 낸 응답을 우리가 못 읽은 것 — 모델 성능의 일부다.
            record["scores"] = None
            record["parse_failure"] = f"{type(error).__name__}: {error}"
            record["failure_kind"] = "parse_failure"
    except Exception as error:
        # HTTP·네트워크 장애는 우리 인프라 문제이지 모델 성능이 아니다.
        # 별도 종류로 남겨 채점에서 분리 집계하고, 재실행 대상으로 삼는다.
        record["scores"] = None
        record["parse_failure"] = f"{type(error).__name__}: {error}"
        record["failure_kind"] = "api_error"
    target.write_text(
        json.dumps(record, ensure_ascii=False, sort_keys=True), encoding="utf-8"
    )
    return record


def run_model(
    model: str,
    rows: list[dict[str, Any]],
    audio_root: Path,
    raw_dir: Path,
    key: str,
    temperature: float,
    timeout: int,
    max_retries: int,
    concurrency: int = 1,
) -> dict[str, Any]:
    from concurrent.futures import ThreadPoolExecutor, as_completed

    out_dir = raw_dir / model
    out_dir.mkdir(parents=True, exist_ok=True)
    tokens = 0
    latencies: list[float] = []
    failures = 0
    done = 0
    started = time.monotonic()
    with ThreadPoolExecutor(max_workers=max(1, concurrency)) as pool:
        futures = {
            pool.submit(
                run_one, model, row, audio_root, out_dir, key, temperature, timeout, max_retries
            ): row
            for row in rows
        }
        for index, future in enumerate(as_completed(futures), start=1):
            record = future.result()
            done += 1
            if record is None:
                continue
            if record.get("latency_sec") is not None:
                latencies.append(record["latency_sec"])
            tokens += (record.get("usage") or {}).get("totalTokenCount") or 0
            if record.get("parse_failure"):
                failures += 1
            if index % 100 == 0:
                print(f"  {model}: {index}/{len(rows)} (실패 {failures})", flush=True)
    wall = time.monotonic() - started
    return {
        "model": model,
        "items": done,
        "parse_failures": failures,
        "total_tokens": tokens,
        "wall_sec": round(wall, 2),
        "median_latency_sec": (
            round(sorted(latencies)[len(latencies) // 2], 3) if latencies else None
        ),
        "items_per_sec": round(len(latencies) / wall, 4) if latencies and wall else None,
    }


def load_config(path: Path) -> dict[str, Any]:
    import yaml

    return yaml.safe_load(path.read_text(encoding="utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=STUDY_ROOT / "configs" / "default.yaml")
    parser.add_argument("--manifest", type=Path, default=None)
    parser.add_argument("--models", nargs="*", default=None, help="설정 대신 쓸 모델 id")
    parser.add_argument("--limit", type=int, default=None, help="앞에서 N개만 (smoke run)")
    parser.add_argument("--raw-dir", type=Path, default=None)
    parser.add_argument("--concurrency", type=int, default=8)
    args = parser.parse_args()

    load_dotenv(REPO_ROOT / ".env")
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise SystemExit("GEMINI_API_KEY 미설정")

    config = load_config(args.config)
    track = config["gemini_track"]
    manifest = args.manifest or (STUDY_ROOT / config["manifest"]["out"])
    audio_root = (STUDY_ROOT / config["audio_root"]).resolve()
    raw_dir = args.raw_dir or (STUDY_ROOT / track["raw_dir"])

    rows = [json.loads(line) for line in manifest.read_text(encoding="utf-8").splitlines()]
    if args.limit:
        rows = rows[: args.limit]

    summaries = []
    for model in args.models or track["models"]:
        print(f"[{model}] {len(rows)}건", flush=True)
        summary = run_model(
            model,
            rows,
            audio_root,
            raw_dir,
            key,
            float(track["temperature"]),
            int(track["timeout_sec"]),
            int(track["max_retries"]),
            args.concurrency,
        )
        summaries.append(summary)
        print(f"  -> {json.dumps(summary, ensure_ascii=False)}", flush=True)

    ledger_path = STUDY_ROOT / "artifacts" / "results" / "cost-ledger.json"
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    ledger = json.loads(ledger_path.read_text(encoding="utf-8")) if ledger_path.exists() else {"runs": []}
    ledger["runs"].append({"track": "gemini", "items": len(rows), "models": summaries})
    ledger_path.write_text(
        json.dumps(ledger, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(summaries, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
