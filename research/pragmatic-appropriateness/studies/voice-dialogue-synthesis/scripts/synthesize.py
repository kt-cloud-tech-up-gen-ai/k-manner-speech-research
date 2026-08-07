#!/usr/bin/env python3
"""gpt-4o-mini-tts로 발화별 24kHz wav 마스터를 합성한다.

- 체크포인트: 유효한 기존 파일은 건너뛰므로 중단 후 재실행하면 이어서 진행된다.
- --pilot: 잘된/잘못된 문장 균형 10건만 합성하고 비용 외삽을 보고한다.
- 실패 항목은 조용히 건너뛰지 않고 마지막에 data_id 목록으로 보고한다.
"""

import argparse
import json
import random
import sys
import time

import numpy as np
import soundfile as sf
from openai import OpenAI

import common

MODEL = "gpt-4o-mini-tts"
MIN_DURATION_SECONDS = 0.3
MIN_RMS = 1e-4
# 공식 단가(2026-07 확인 필요): 텍스트 입력 $0.60/1M tokens, 오디오 출력 ≈ $0.015/분
AUDIO_USD_PER_MINUTE = 0.015


def wav_is_valid(path):
    if not path.exists() or path.stat().st_size == 0:
        return False
    try:
        data, samplerate = sf.read(path, dtype="float32")
    except Exception:
        return False
    duration = len(data) / samplerate
    rms = float(np.sqrt(np.mean(np.square(data)))) if len(data) else 0.0
    return duration >= MIN_DURATION_SECONDS and rms >= MIN_RMS


def load_tone_map():
    with open(common.TONE_JSONL, encoding="utf-8") as handle:
        return {row["data_id"]: row for row in map(json.loads, handle) if row}


def select_rows(rows, pilot, limit):
    if pilot:
        rng = random.Random(42)
        bad = [r for r in rows if r["gold_label"] == "잘못된 문장"]
        good = [r for r in rows if r["gold_label"] == "잘된 문장"]
        return rng.sample(bad, 5) + rng.sample(good, 5)
    if limit:
        return rows[:limit]
    return rows


def synthesize_one(client, row, tone, out_path, max_retries=3):
    last_error = None
    for attempt in range(1, max_retries + 1):
        started = time.perf_counter()
        try:
            response = client.audio.speech.create(
                model=MODEL,
                voice=tone["voice"],
                input=row["text"],
                instructions=tone["instructions"],
                response_format="wav",
            )
            out_path.write_bytes(response.content)
            if not wav_is_valid(out_path):
                raise ValueError("생성 파일이 검증(길이/RMS)을 통과하지 못했습니다.")
            return time.perf_counter() - started, None
        except Exception as error:
            last_error = error
            out_path.unlink(missing_ok=True)
            if attempt < max_retries:
                time.sleep(2 * attempt)
    return 0.0, repr(last_error)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pilot", action="store_true", help="균형 10건 파일럿")
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    common.load_env_file()
    import os
    if not os.environ.get("OPENAI_API_KEY"):
        sys.exit("OPENAI_API_KEY가 없습니다. scripts/check_env.py 안내를 참고하세요.")

    rows = common.load_dataset()
    common.validate_dataset(rows)
    tone_map = load_tone_map()
    selected = select_rows(rows, args.pilot, args.limit)
    common.MASTER_DIR.mkdir(parents=True, exist_ok=True)
    common.CHECKPOINT_DIR.mkdir(parents=True, exist_ok=True)
    log_path = common.CHECKPOINT_DIR / "synthesis_log.jsonl"

    client = OpenAI()
    pending = [
        row for row in selected
        if not wav_is_valid(common.MASTER_DIR / f"{row['data_id']}.wav")
    ]
    print(f"선택 {len(selected)}건, 기존 유효 {len(selected) - len(pending)}건, 합성 대상 {len(pending)}건", flush=True)

    failures = []
    total_audio_seconds = 0.0
    with open(log_path, "a", encoding="utf-8") as log:
        for number, row in enumerate(pending, start=1):
            tone = tone_map[row["data_id"]]
            out_path = common.MASTER_DIR / f"{row['data_id']}.wav"
            elapsed, error = synthesize_one(client, row, tone, out_path)
            if error:
                failures.append((row["data_id"], error))
                status = "FAIL"
                duration = 0.0
            else:
                data, samplerate = sf.read(out_path)
                duration = len(data) / samplerate
                total_audio_seconds += duration
                status = "ok"
            log.write(json.dumps({
                "data_id": row["data_id"], "status": status, "error": error or "",
                "elapsed_seconds": round(elapsed, 3),
                "audio_seconds": round(duration, 3), "voice": tone["voice"],
            }, ensure_ascii=False) + "\n")
            log.flush()
            if number == 1 or number % 20 == 0 or number == len(pending):
                print(f"{number}/{len(pending)} {status} {row['data_id']} ({duration:.1f}s)", flush=True)

    print(f"\n합성 오디오 합계: {total_audio_seconds / 60:.1f}분")
    estimated = total_audio_seconds / 60 * AUDIO_USD_PER_MINUTE
    print(f"이번 실행 추정 비용: ${estimated:.3f} (오디오 분당 ${AUDIO_USD_PER_MINUTE})")
    if args.pilot and pending:
        per_item = total_audio_seconds / max(1, len(pending) - len(failures))
        full_minutes = per_item * common.EXPECTED_ROWS / 60
        print(f"전량(938건) 외삽: 약 {full_minutes:.0f}분 오디오 ≈ ${full_minutes * AUDIO_USD_PER_MINUTE:.2f}")
    if failures:
        print(f"\n실패 {len(failures)}건:", file=sys.stderr)
        for data_id, error in failures:
            print(f"  {data_id}: {error[:200]}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
