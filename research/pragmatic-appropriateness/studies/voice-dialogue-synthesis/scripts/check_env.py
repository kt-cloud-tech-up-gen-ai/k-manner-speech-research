#!/usr/bin/env python3
"""실행 전 환경 게이트. 미충족 항목이 있으면 비-0 종료한다."""

import os
import sys

import common


def main():
    failures = []
    common.load_env_file()

    try:
        rows = common.load_dataset()
        common.validate_dataset(rows)
        print(f"[OK] 데이터셋: {len(rows)}행 / 시나리오 {common.EXPECTED_SCENARIOS}개")
    except (FileNotFoundError, ValueError) as error:
        failures.append(f"데이터셋: {error}")

    if os.environ.get("OPENAI_API_KEY"):
        print("[OK] OPENAI_API_KEY 설정됨")
    else:
        failures.append(
            "OPENAI_API_KEY 미설정 — TTS 합성(T4/T5) 실행 불가. "
            f"{common.STUDY_ROOT / '.env'} 파일에 OPENAI_API_KEY=... 를 넣거나 환경변수로 지정하세요."
        )

    print(f"[INFO] 오디오 저장 위치: {common.AUDIO_ROOT} (repo 외부, 미커밋)")

    if failures:
        for failure in failures:
            print(f"[FAIL] {failure}", file=sys.stderr)
        sys.exit(1)
    print("[OK] 환경 게이트 통과")


if __name__ == "__main__":
    main()
