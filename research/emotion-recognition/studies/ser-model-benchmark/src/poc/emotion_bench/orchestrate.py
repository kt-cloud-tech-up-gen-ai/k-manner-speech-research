"""독립 후보 lane을 병렬 실행한다."""

from __future__ import annotations

import argparse
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict
from pathlib import Path

from poc.emotion_bench.cli_runner import Candidate, run_batch


def _candidate(value: str) -> Candidate:
    parts = value.split(":")
    if len(parts) != 3:
        raise argparse.ArgumentTypeError("candidate 형식: provider:model:effort")
    return Candidate(*parts)


def _slug(candidate: Candidate) -> str:
    return "-".join((candidate.provider, candidate.model, candidate.effort)).replace("/", "_")


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    tmp.replace(path)


def _run_candidate(
    candidate: Candidate,
    manifest: dict,
    out_dir: Path,
    batch_size: int,
    timeout_sec: int,
    retries: int,
) -> dict:
    items = manifest["items"]
    batches = []
    for start in range(0, len(items), batch_size):
        batch = run_batch(
            candidate,
            items[start : start + batch_size],
            timeout_sec,
            retries,
            manifest.get("prompt_context"),
        )
        batches.append(batch)
    artifact = {
        "schema_version": 1,
        "item_set_sha256": manifest["item_set_sha256"],
        "candidate": asdict(candidate),
        "batches": batches,
    }
    path = out_dir / f"{_slug(candidate)}.json"
    _write_json(path, artifact)
    return {
        "candidate": asdict(candidate),
        "path": str(path),
        "n_batches": len(batches),
        "all_final_ok": all(batch["final_ok"] for batch in batches),
        "latency_sec": round(sum(batch["latency_sec"] for batch in batches), 6),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--candidate", type=_candidate, action="append", required=True)
    parser.add_argument("--max-workers", type=int, default=3)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--timeout-sec", type=int, default=600)
    parser.add_argument("--retries", type=int, default=1)
    args = parser.parse_args()

    manifest = json.loads(args.input.read_text(encoding="utf-8"))
    with ThreadPoolExecutor(max_workers=args.max_workers) as pool:
        futures = [
            pool.submit(
                _run_candidate,
                candidate,
                manifest,
                args.out_dir,
                args.batch_size,
                args.timeout_sec,
                args.retries,
            )
            for candidate in args.candidate
        ]
        for future in as_completed(futures):
            print(json.dumps(future.result(), ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
