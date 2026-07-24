"""Claude Code와 Codex의 공통 표현 분류 실행기."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import tempfile
import time
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Sequence

from poc.emotion_bench.dataset import LABELS


@dataclass(frozen=True, slots=True)
class Candidate:
    provider: str
    model: str
    effort: str


def _schema_path() -> Path:
    return Path(__file__).with_name("predictions.schema.json")


def build_prompt(
    items: Sequence[dict[str, Any]],
    prompt_context: dict[str, Any] | None = None,
) -> str:
    compact = json.dumps(items, ensure_ascii=False, separators=(",", ":"))
    calibration = ""
    if prompt_context:
        calibration = f"""
Supervised calibration from a disjoint training set is provided below.
For each label, values are median speaker-relative z-scores. Compare each item to
the prototypes jointly; no single feature is decisive.
{json.dumps(prompt_context, ensure_ascii=False, separators=(",", ":"))}
"""
    return f"""You are classifying emotion from Korean speech acoustics.
The spoken lexical phrase is intentionally fixed, so use only the acoustic evidence.

Allowed labels:
- angry: tense or forceful delivery, often high energy, abrupt dynamics, or compressed phrasing
- happy: bright, lively, energetic delivery, often wider pitch motion
- neutral: comparatively unmarked, stable delivery without strong emotional activation
- sad: subdued, low-energy or slow delivery, often reduced pitch/energy motion

Raw pitch and intensity differ by speaker. Prefer speaker_relative_z for cross-speaker judgment,
while duration, pitch range, final slope, rhythm, pauses, and voiced ratio remain useful.
Classify every item exactly once. Preserve each opaque id exactly. Do not add explanations.
Return only the JSON object required by the schema.
{calibration}

Items:
{compact}
"""


def _validate_predictions(
    payload: dict[str, Any],
    expected_ids: Sequence[str],
) -> list[dict[str, str]]:
    rows = payload.get("predictions")
    if not isinstance(rows, list):
        raise ValueError("predictions 배열이 없습니다")
    expected = list(expected_ids)
    by_id: dict[str, str] = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("prediction row가 object가 아닙니다")
        item_id, label = row.get("id"), row.get("label")
        if item_id in by_id:
            raise ValueError(f"중복 prediction ID: {item_id}")
        if label not in LABELS:
            raise ValueError(f"불법 라벨: {label!r}")
        by_id[str(item_id)] = str(label)
    if set(by_id) != set(expected):
        missing = sorted(set(expected) - set(by_id))
        extra = sorted(set(by_id) - set(expected))
        raise ValueError(f"ID mismatch missing={missing} extra={extra}")
    return [{"id": item_id, "label": by_id[item_id]} for item_id in expected]


def _run_claude(
    candidate: Candidate,
    prompt: str,
    expected_ids: Sequence[str],
    timeout_sec: int,
) -> tuple[list[dict[str, str]], dict[str, Any], str]:
    schema_payload = json.loads(_schema_path().read_text(encoding="utf-8"))
    # Claude Code 2.1.218 accepts the schema keywords but rejects the 2020-12
    # metaschema URI during CLI-side validation.
    schema_payload.pop("$schema", None)
    schema = json.dumps(schema_payload, separators=(",", ":"))
    command = [
        "claude",
        "-p",
        "--model",
        candidate.model,
        "--effort",
        candidate.effort,
        "--output-format",
        "json",
        "--json-schema",
        schema,
        "--no-session-persistence",
        "--disable-slash-commands",
        "--safe-mode",
        "--tools",
        "",
        "--system-prompt",
        "Return only data matching the requested JSON schema.",
    ]
    proc = subprocess.run(
        command,
        input=prompt,
        text=True,
        capture_output=True,
        timeout=timeout_sec,
        check=False,
    )
    if proc.returncode:
        raise RuntimeError(f"Claude exit={proc.returncode}: {proc.stderr[-2000:]}")
    envelope = json.loads(proc.stdout)
    structured = envelope.get("structured_output")
    if structured is None:
        structured = json.loads(envelope["result"])
    return _validate_predictions(structured, expected_ids), envelope, proc.stderr


def _run_codex(
    candidate: Candidate,
    prompt: str,
    expected_ids: Sequence[str],
    timeout_sec: int,
) -> tuple[list[dict[str, str]], dict[str, Any], str]:
    with tempfile.TemporaryDirectory(prefix="kms-codex-bench-") as tmp_dir:
        result_path = Path(tmp_dir) / "result.json"
        command = [
            "codex",
            "exec",
            "-",
            "-m",
            candidate.model,
            "-c",
            f'model_reasoning_effort="{candidate.effort}"',
            "--output-schema",
            str(_schema_path()),
            "--output-last-message",
            str(result_path),
            "--ephemeral",
            "--ignore-user-config",
            "--ignore-rules",
            "--skip-git-repo-check",
            "-s",
            "read-only",
            "-C",
            tmp_dir,
            "--json",
        ]
        proc = subprocess.run(
            command,
            input=prompt,
            text=True,
            capture_output=True,
            timeout=timeout_sec,
            check=False,
        )
        if proc.returncode:
            raise RuntimeError(f"Codex exit={proc.returncode}: {proc.stderr[-2000:]}")
        payload = json.loads(result_path.read_text(encoding="utf-8"))
        events = [
            json.loads(line)
            for line in proc.stdout.splitlines()
            if line.strip().startswith("{")
        ]
    return _validate_predictions(payload, expected_ids), {"events": events}, proc.stderr


def run_batch(
    candidate: Candidate,
    items: Sequence[dict[str, Any]],
    timeout_sec: int,
    retries: int,
    prompt_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    expected_ids = [str(item["id"]) for item in items]
    prompt = build_prompt(items, prompt_context)
    attempts: list[dict[str, Any]] = []
    predictions: list[dict[str, str | None]] | None = None
    telemetry: dict[str, Any] = {}
    stderr = ""
    elapsed = 0.0
    for attempt_no in range(1, retries + 2):
        started = time.perf_counter()
        try:
            if candidate.provider == "claude":
                predictions, telemetry, stderr = _run_claude(
                    candidate, prompt, expected_ids, timeout_sec
                )
            elif candidate.provider == "codex":
                predictions, telemetry, stderr = _run_codex(
                    candidate, prompt, expected_ids, timeout_sec
                )
            else:
                raise ValueError(f"알 수 없는 provider: {candidate.provider}")
            attempt_elapsed = time.perf_counter() - started
            elapsed += attempt_elapsed
            attempts.append(
                {
                    "attempt": attempt_no,
                    "latency_sec": round(attempt_elapsed, 6),
                    "status": "ok",
                }
            )
            break
        except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
            attempt_elapsed = time.perf_counter() - started
            elapsed += attempt_elapsed
            attempts.append(
                {
                    "attempt": attempt_no,
                    "latency_sec": round(attempt_elapsed, 6),
                    "status": "error",
                    "error_type": type(exc).__name__,
                    "error": str(exc)[-2000:],
                }
            )
    if predictions is None:
        predictions = [{"id": item_id, "label": None} for item_id in expected_ids]
    return {
        "candidate": asdict(candidate),
        "started_at": datetime.now(UTC).isoformat(),
        "n_items": len(items),
        "latency_sec": round(elapsed, 6),
        "latency_sec_per_item_effective": round(elapsed / len(items), 6),
        "predictions": predictions,
        "telemetry": telemetry,
        "attempts": attempts,
        "first_attempt_ok": attempts[0]["status"] == "ok",
        "final_ok": attempts[-1]["status"] == "ok",
        "stderr_tail": stderr[-2000:],
    }


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    tmp.replace(path)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--provider", choices=("claude", "codex"), required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--effort", choices=("low", "medium", "high", "xhigh", "max"), required=True)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--max-items", type=int)
    parser.add_argument("--timeout-sec", type=int, default=600)
    parser.add_argument("--retries", type=int, default=1)
    args = parser.parse_args()

    manifest = json.loads(args.input.read_text(encoding="utf-8"))
    items = manifest["items"]
    if args.max_items is not None:
        if args.max_items < 1:
            raise ValueError("--max-items must be at least 1")
        items = items[: args.max_items]
    candidate = Candidate(args.provider, args.model, args.effort)
    batches = []
    for start in range(0, len(items), args.batch_size):
        batch = run_batch(
            candidate,
            items[start : start + args.batch_size],
            args.timeout_sec,
            args.retries,
            manifest.get("prompt_context"),
        )
        batches.append(batch)
        print(
            json.dumps(
                {
                    "candidate": asdict(candidate),
                    "batch": len(batches),
                    "n": batch["n_items"],
                    "latency_sec": batch["latency_sec"],
                },
                ensure_ascii=False,
            ),
            flush=True,
        )
    _write_json(
        args.out,
        {
            "schema_version": 1,
            "item_set_sha256": hashlib.sha256(
                json.dumps(items, sort_keys=True, ensure_ascii=False).encode()
            ).hexdigest(),
            "source_item_set_sha256": manifest["item_set_sha256"],
            "candidate": asdict(candidate),
            "batches": batches,
        },
    )


if __name__ == "__main__":
    main()
