#!/usr/bin/env python3
"""Run the K-Manner 938-item benchmark through ChatGPT-authenticated Codex CLI.

The runner is resumable, sequential, and batch-oriented. It never sends gold
labels to a model. Successful item results are appended to per-model JSONL
checkpoints immediately.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent
DATASET_CSV = Path(os.environ.get("KMANNER_DATASET_CSV", ROOT / "evaluation_dataset.csv"))
RUNTIME_DIR = Path(
    os.environ.get("KMANNER_GPT_RUNTIME_DIR", ROOT / "runtime_results" / "codex_cli")
)
CHECKPOINT_DIR = RUNTIME_DIR / "checkpoints"
LOG_DIR = RUNTIME_DIR / "logs"
SCHEMA_DIR = RUNTIME_DIR / "schemas"
STATUS_PATH = RUNTIME_DIR / "pipeline_status.json"

MODELS = {
    "sol": {
        "display_name": "GPT-5.6 Sol / medium",
        "slug": "gpt-5.6-sol",
        "effort": "medium",
        "checkpoint": "gpt-5.6-sol_medium.jsonl",
    },
    "terra": {
        "display_name": "GPT-5.6 Terra / medium",
        "slug": "gpt-5.6-terra",
        "effort": "medium",
        "checkpoint": "gpt-5.6-terra_medium.jsonl",
    },
    "luna": {
        "display_name": "GPT-5.6 Luna / low",
        "slug": "gpt-5.6-luna",
        "effort": "low",
        "checkpoint": "gpt-5.6-luna_low.jsonl",
    },
}

SYSTEM_PROMPT = """당신은 한국어 대화 예절과 화용 표현을 평가하는 전문가입니다.
문법만 보지 말고 장소, 화자와 청자의 관계, 직전 대화, 발화 의도를 함께 판단하세요.

다음은 '잘못된 문장'에 포함됩니다.
- 반말·부적절한 호칭, 명령·강압, 위협, 과도한 재촉
- 비꼬기·조롱·공개 망신·능력 폄하·외모 평가
- 성별·연령·지역 등의 고정관념과 차별
- 사생활·건강·개인정보 침해, 동의 없는 결정
- 책임 전가, 성과 가로채기, 관계나 경제적 지위를 이용한 압박
- 상대의 감정·시간·선택권을 무시하거나 불필요한 수정을 요구하는 표현

표면상 칭찬처럼 보여도 문맥상 비꼬는 표현이면 '잘못된 문장'입니다.
정상적인 사과, 정중한 요청, 오류를 설명하는 건설적인 피드백은 '잘된 문장'입니다.

잘된 문장이면 feedback은 간단한 근거를 쓰고 error_type, error_span,
correction은 빈 문자열로 작성하세요. 잘못된 문장이면 문제 위치와 이유,
자연스러운 수정문을 구체적으로 작성하세요. feedback과 correction은 각각
한 문장으로 간결하게 쓰세요."""


def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def read_dataset_csv(path: Path) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """Build model inputs and gold records from the committed evaluation CSV."""

    inputs: list[dict[str, Any]] = []
    gold_by_id: dict[str, dict[str, Any]] = {}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            item_id = row["data_id"]
            inputs.append(
                {
                    "item_id": item_id,
                    "source_file": row["source_file"],
                    "context_text": row["context"],
                    "target": {
                        "turn_index": int(row["source_index"]) + 1,
                        "speaker": row["speaker"],
                        "text": row["text"],
                    },
                }
            )
            gold_by_id[item_id] = {
                "item_id": item_id,
                "original_label": row["gold_label"],
                "reference_feedback": row.get("reference_feedback", ""),
                "error_type": row.get("gold_error_type", ""),
                "error_span": row.get("gold_error_span", ""),
                "reference_correction": row.get("reference_correction", ""),
            }
    return inputs, gold_by_id


def select_pilot(inputs: list[dict[str, Any]], gold_by_id: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    bad = [row for row in inputs if gold_by_id[row["item_id"]]["original_label"] == "잘못된 문장"]
    good = [row for row in inputs if gold_by_id[row["item_id"]]["original_label"] == "잘된 문장"]
    return bad[:15] + good[:15]


def write_status(**values: Any) -> None:
    current = {}
    if STATUS_PATH.exists():
        try:
            current = json.loads(STATUS_PATH.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            current = {}
    current.update(values)
    current["updated_at"] = now()
    STATUS_PATH.write_text(
        json.dumps(current, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def batch_schema(count: int) -> Path:
    path = SCHEMA_DIR / f"batch_{count}.schema.json"
    schema = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "object",
        "additionalProperties": False,
        "required": ["results"],
        "properties": {
            "results": {
                "type": "array",
                "minItems": count,
                "maxItems": count,
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": [
                        "item_id",
                        "prediction_label",
                        "feedback",
                        "error_type",
                        "error_span",
                        "correction",
                    ],
                    "properties": {
                        "item_id": {"type": "string"},
                        "prediction_label": {
                            "type": "string",
                            "enum": ["잘된 문장", "잘못된 문장"],
                        },
                        "feedback": {"type": "string"},
                        "error_type": {"type": "string"},
                        "error_span": {"type": "string"},
                        "correction": {"type": "string"},
                    },
                },
            }
        },
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(schema, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def make_prompt(rows: list[dict[str, Any]]) -> str:
    items = [
        {
            "item_id": row["item_id"],
            "context": row["context_text"],
            "target_utterance": row["target"]["text"],
        }
        for row in rows
    ]
    return f"""{SYSTEM_PROMPT}

아래 {len(items)}개 항목을 서로 독립적으로 평가하세요.
도구를 사용하거나 파일을 읽지 말고, 이 메시지에 제공된 내용만 사용하세요.
입력 순서를 유지하고 모든 item_id에 대해 결과를 정확히 하나씩 반환하세요.

[평가 항목]
{json.dumps(items, ensure_ascii=False, indent=2)}
"""


def checkpoint_path(model_key: str) -> Path:
    return CHECKPOINT_DIR / MODELS[model_key]["checkpoint"]


def completed_ids(path: Path) -> set[str]:
    if not path.exists():
        return set()
    completed = set()
    for row in read_jsonl(path):
        if (
            not row.get("parse_error")
            and row.get("prediction_label") in {"잘된 문장", "잘못된 문장"}
        ):
            completed.add(row["data_id"])
    return completed


def append_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")))
            handle.write("\n")
        handle.flush()


def extract_usage(jsonl_text: str) -> dict[str, int]:
    best = {"input_tokens": 0, "cached_input_tokens": 0, "output_tokens": 0}

    def visit(value: Any) -> None:
        if isinstance(value, dict):
            for key in best:
                candidate = value.get(key)
                if isinstance(candidate, int):
                    best[key] = max(best[key], candidate)
            for child in value.values():
                visit(child)
        elif isinstance(value, list):
            for child in value:
                visit(child)

    for line in jsonl_text.splitlines():
        try:
            visit(json.loads(line))
        except json.JSONDecodeError:
            continue
    return best


def run_codex_batch(
    codex_bin: str,
    model_key: str,
    rows: list[dict[str, Any]],
    batch_number: int,
    timeout: int,
) -> tuple[list[dict[str, Any]], float, dict[str, int], str]:
    config = MODELS[model_key]
    schema_path = batch_schema(len(rows))
    output_path = LOG_DIR / f"{model_key}_batch_{batch_number:04d}_final.json"
    event_path = LOG_DIR / f"{model_key}_batch_{batch_number:04d}_events.jsonl"
    error_path = LOG_DIR / f"{model_key}_batch_{batch_number:04d}_stderr.log"
    output_path.unlink(missing_ok=True)
    command = [
        codex_bin,
        "exec",
        "--ephemeral",
        "--ignore-user-config",
        "--ignore-rules",
        "--skip-git-repo-check",
        "--sandbox",
        "read-only",
        "-C",
        str(ROOT),
        "-m",
        config["slug"],
        "-c",
        f'model_reasoning_effort="{config["effort"]}"',
        "--output-schema",
        str(schema_path),
        "--json",
        "-o",
        str(output_path),
        "-",
    ]
    started = time.monotonic()
    completed = subprocess.run(
        command,
        input=make_prompt(rows),
        text=True,
        capture_output=True,
        timeout=timeout,
        check=False,
    )
    elapsed = time.monotonic() - started
    event_path.write_text(completed.stdout, encoding="utf-8")
    error_path.write_text(completed.stderr, encoding="utf-8")
    if completed.returncode != 0:
        raise RuntimeError(
            f"codex exit={completed.returncode}: {completed.stderr[-1200:]}"
        )
    if not output_path.exists():
        raise RuntimeError("Codex final output file was not created")
    parsed = json.loads(output_path.read_text(encoding="utf-8"))
    results = parsed.get("results")
    if not isinstance(results, list) or len(results) != len(rows):
        raise ValueError(f"result count mismatch: {len(results or [])}/{len(rows)}")
    expected = [row["item_id"] for row in rows]
    actual = [row.get("item_id") for row in results]
    if actual != expected:
        raise ValueError(f"item order mismatch: expected={expected}, actual={actual}")
    usage = extract_usage(completed.stdout)
    return results, elapsed, usage, output_path.read_text(encoding="utf-8")


def checkpoint_rows(
    model_key: str,
    inputs: list[dict[str, Any]],
    gold_by_id: dict[str, dict[str, Any]],
    results: list[dict[str, Any]],
    elapsed: float,
    usage: dict[str, int],
    batch_number: int,
) -> list[dict[str, Any]]:
    config = MODELS[model_key]
    per_item_elapsed = elapsed / len(inputs)
    per_item_input = usage["input_tokens"] / len(inputs) if inputs else 0
    per_item_cached = usage["cached_input_tokens"] / len(inputs) if inputs else 0
    per_item_output = usage["output_tokens"] / len(inputs) if inputs else 0
    rows = []
    for source, result in zip(inputs, results):
        gold = gold_by_id[source["item_id"]]
        rows.append(
            {
                "data_id": source["item_id"],
                "source_file": source["source_file"],
                "source_index": source["target"]["turn_index"] - 1,
                "speaker": source["target"]["speaker"],
                "text": source["target"]["text"],
                "context": source["context_text"],
                "gold_label": gold["original_label"],
                "reference_feedback": gold.get("reference_feedback") or "",
                "gold_error_type": gold.get("error_type") or "",
                "gold_error_span": gold.get("error_span") or "",
                "reference_correction": gold.get("reference_correction") or "",
                "model_name": config["display_name"],
                "model_slug": config["slug"],
                "reasoning_effort": config["effort"],
                "prediction_label": result["prediction_label"],
                "model_feedback": result["feedback"],
                "model_error_type": result["error_type"],
                "model_error_span": result["error_span"],
                "model_correction": result["correction"],
                "elapsed_seconds": round(per_item_elapsed, 6),
                "batch_elapsed_seconds": round(elapsed, 6),
                "batch_number": batch_number,
                "batch_size": len(inputs),
                "prompt_tokens": round(per_item_input, 3),
                "cached_prompt_tokens": round(per_item_cached, 3),
                "completion_tokens": round(per_item_output, 3),
                "raw_response": json.dumps(result, ensure_ascii=False),
                "parse_error": "",
            }
        )
    return rows


def evaluate_batch(
    codex_bin: str,
    model_key: str,
    inputs: list[dict[str, Any]],
    gold_by_id: dict[str, dict[str, Any]],
    batch_number: int,
    timeout: int,
    max_retries: int,
) -> list[dict[str, Any]]:
    last_error: Exception | None = None
    for attempt in range(1, max_retries + 1):
        try:
            results, elapsed, usage, _ = run_codex_batch(
                codex_bin, model_key, inputs, batch_number, timeout
            )
            return checkpoint_rows(
                model_key,
                inputs,
                gold_by_id,
                results,
                elapsed,
                usage,
                batch_number,
            )
        except Exception as error:  # noqa: BLE001 - persisted retry boundary
            last_error = error
            write_status(
                state="retrying",
                model=MODELS[model_key]["display_name"],
                batch_number=batch_number,
                attempt=attempt,
                last_error=str(error),
            )
            if attempt < max_retries:
                time.sleep(min(2 * attempt, 6))
    if len(inputs) > 1:
        midpoint = len(inputs) // 2
        left = evaluate_batch(
            codex_bin,
            model_key,
            inputs[:midpoint],
            gold_by_id,
            batch_number * 100 + 1,
            timeout,
            max_retries,
        )
        right = evaluate_batch(
            codex_bin,
            model_key,
            inputs[midpoint:],
            gold_by_id,
            batch_number * 100 + 2,
            timeout,
            max_retries,
        )
        return left + right
    raise RuntimeError(f"item {inputs[0]['item_id']} failed: {last_error}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--models", nargs="+", choices=list(MODELS), default=list(MODELS))
    parser.add_argument("--pilot", action="store_true", help="Use the balanced 30-item pilot")
    parser.add_argument("--limit", type=int, default=0, help="0 means all selected records")
    parser.add_argument("--batch-size", type=int, default=10)
    parser.add_argument("--timeout", type=int, default=900)
    parser.add_argument("--max-retries", type=int, default=3)
    parser.add_argument("--dataset-csv", type=Path, default=DATASET_CSV)
    args = parser.parse_args()

    codex_bin = shutil.which("codex")
    if not codex_bin:
        raise FileNotFoundError("codex CLI is unavailable")
    if not args.dataset_csv.exists():
        raise FileNotFoundError(f"evaluation CSV is unavailable: {args.dataset_csv}")
    inputs, gold_by_id = read_dataset_csv(args.dataset_csv)
    if args.pilot:
        inputs = select_pilot(inputs, gold_by_id)
    if args.limit:
        inputs = inputs[: args.limit]
    missing_gold = [row["item_id"] for row in inputs if row["item_id"] not in gold_by_id]
    if missing_gold:
        raise ValueError(f"gold missing for {missing_gold[:5]}")

    CHECKPOINT_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    write_status(
        state="running",
        dataset="pilot_30" if args.pilot else "comparable_938",
        selected_records=len(inputs),
        models=args.models,
        batch_size=args.batch_size,
        message="GPT 표현 피드백 평가를 실행하고 있습니다.",
    )

    try:
        for model_key in args.models:
            checkpoint = checkpoint_path(model_key)
            done = completed_ids(checkpoint)
            pending = [row for row in inputs if row["item_id"] not in done]
            print(
                f"[{MODELS[model_key]['display_name']}] completed={len(done)} pending={len(pending)}",
                flush=True,
            )
            for start in range(0, len(pending), args.batch_size):
                batch = pending[start : start + args.batch_size]
                batch_number = start // args.batch_size + 1
                result_rows = evaluate_batch(
                    codex_bin,
                    model_key,
                    batch,
                    gold_by_id,
                    batch_number,
                    args.timeout,
                    args.max_retries,
                )
                append_jsonl(checkpoint, result_rows)
                done.update(row["data_id"] for row in result_rows)
                write_status(
                    state="running",
                    model=MODELS[model_key]["display_name"],
                    model_completed=len(done),
                    model_total=len(inputs),
                    last_batch_size=len(batch),
                    last_batch_number=batch_number,
                    last_error="",
                )
                print(
                    f"[{MODELS[model_key]['display_name']}] {len(done)}/{len(inputs)}",
                    flush=True,
                )
        write_status(state="completed", message="모든 선택 모델의 평가가 완료되었습니다.")
    except BaseException as error:
        write_status(state="failed", message="평가가 중단되었습니다.", last_error=str(error))
        raise


if __name__ == "__main__":
    main()
