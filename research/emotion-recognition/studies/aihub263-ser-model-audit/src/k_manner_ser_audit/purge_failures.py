"""인프라 장애(`api_error`)로 남은 결과 파일을 지워 재실행 대상으로 되돌린다.

`run_gemini_track` 은 결과 파일이 있으면 건너뛴다. HTTP 429(크레딧 소진) 같은
우리 쪽 장애로 기록된 실패까지 남아 있으면 재실행이 그 항목을 영원히 건너뛴다.
모델 응답 문제(`parse_failure`)는 성능의 일부이므로 **지우지 않는다**.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

STUDY_ROOT = Path(__file__).resolve().parents[2]


def purge(raw_dir: Path, kinds: set[str], dry_run: bool) -> Counter:
    removed: Counter = Counter()
    for path in sorted(raw_dir.glob("*/*.json")):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            removed[f"{path.parent.name}:corrupt"] += 1
            if not dry_run:
                path.unlink()
            continue
        kind = record.get("failure_kind")
        if kind is None and record.get("parse_failure"):
            # failure_kind 도입 이전에 기록된 파일. 메시지로 추론한다.
            message = record["parse_failure"]
            kind = "api_error" if message.startswith(("RuntimeError: HTTP", "URLError", "TimeoutError", "ConnectionError")) else "parse_failure"
        if kind in kinds:
            removed[f"{path.parent.name}:{kind}"] += 1
            if not dry_run:
                path.unlink()
    return removed


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-dir", type=Path, default=STUDY_ROOT / "artifacts" / "results" / "raw")
    parser.add_argument(
        "--kinds",
        nargs="*",
        default=["api_error"],
        help="지울 실패 종류. 기본값은 api_error 뿐 — parse_failure 는 성능이라 남긴다",
    )
    parser.add_argument("--apply", action="store_true", help="실제로 지운다(기본은 dry-run)")
    args = parser.parse_args()

    removed = purge(args.raw_dir, set(args.kinds), dry_run=not args.apply)
    mode = "삭제" if args.apply else "dry-run"
    for key, count in sorted(removed.items()):
        print(f"{mode}: {key} {count}건")
    print(f"합계 {sum(removed.values())}건")


if __name__ == "__main__":
    main()
