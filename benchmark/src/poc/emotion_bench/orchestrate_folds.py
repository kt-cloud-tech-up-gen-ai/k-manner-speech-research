"""여러 LOSO suite의 fold×candidate를 하나의 제한된 worker pool로 실행한다."""

from __future__ import annotations

import argparse
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict
from pathlib import Path

from poc.emotion_bench.cli_runner import Candidate, run_batch


def _candidate(value: str) -> Candidate:
    provider, model, effort = value.split(":", 2)
    return Candidate(provider, model, effort)


def _suite(value: str) -> tuple[str, Path]:
    name, path = value.split("=", 1)
    return name, Path(path)


def _slug(candidate: Candidate) -> str:
    return "-".join((candidate.provider, candidate.model, candidate.effort))


def _task(
    suite: str,
    input_path: Path,
    candidate: Candidate,
    out_root: Path,
    timeout_sec: int,
    retries: int,
) -> dict:
    manifest = json.loads(input_path.read_text(encoding="utf-8"))
    batch = run_batch(
        candidate,
        manifest["items"],
        timeout_sec,
        retries,
        manifest.get("prompt_context"),
    )
    artifact = {
        "schema_version": 1,
        "item_set_sha256": manifest["item_set_sha256"],
        "candidate": asdict(candidate),
        "batches": [batch],
    }
    speaker = input_path.name.removesuffix(".input.json")
    path = out_root / suite / speaker / f"{_slug(candidate)}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(
        json.dumps(artifact, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    tmp.replace(path)
    return {
        "suite": suite,
        "speaker": speaker,
        "candidate": asdict(candidate),
        "final_ok": batch["final_ok"],
        "latency_sec": batch["latency_sec"],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--suite", type=_suite, action="append", required=True)
    parser.add_argument("--candidate", type=_candidate, action="append", required=True)
    parser.add_argument("--out-root", type=Path, required=True)
    parser.add_argument("--max-workers", type=int, default=3)
    parser.add_argument("--timeout-sec", type=int, default=600)
    parser.add_argument("--retries", type=int, default=1)
    args = parser.parse_args()

    tasks = []
    for suite, input_dir in args.suite:
        for input_path in sorted(input_dir.glob("*.input.json")):
            for candidate in args.candidate:
                tasks.append((suite, input_path, candidate))
    with ThreadPoolExecutor(max_workers=args.max_workers) as pool:
        futures = [
            pool.submit(
                _task,
                suite,
                input_path,
                candidate,
                args.out_root,
                args.timeout_sec,
                args.retries,
            )
            for suite, input_path, candidate in tasks
        ]
        for future in as_completed(futures):
            print(json.dumps(future.result(), ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
