#!/usr/bin/env python3
"""상위 3개 표현 피드백 모델을 동일한 llama-server 조건으로 평가한다."""

import argparse
import json
import os
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from run_local_cpu_benchmark import (
    SYSTEM_PROMPT,
    load_dataset,
    parse_json_content,
    read_checkpoint,
    select_records,
    start_server,
    stop_server,
    user_prompt,
)


TOP3_DIR = ROOT / "llama-server-top3"
RESULT_DIR = Path(
    os.environ.get("KMANNER_TOP3_RESULT_DIR", TOP3_DIR / "runtime_results")
)
CHECKPOINT_DIR = RESULT_DIR / "checkpoints"

MODEL_CONFIGS = {
    "Kanana-1.5-8B-Instruct-2505": {
        "path": Path(
            os.environ.get(
                "KANANA_GGUF",
                ROOT / "models" / "kanana-1.5-8b-instruct-2505-q4_k_m.gguf",
            )
        ),
        "port": int(os.environ.get("KANANA_PORT", "18101")),
    },
    "HyperCLOVAX-SEED-Vision-Instruct-3B": {
        "path": Path(
            os.environ.get(
                "HYPERCLOVAX_GGUF",
                ROOT / "models" / "HyperCLOVAX-SEED-Vision-Instruct-3B-Q4_K_M.gguf",
            )
        ),
        "port": int(os.environ.get("HYPERCLOVAX_PORT", "18102")),
    },
    "Qwen3-4B-Instruct-2507": {
        "path": Path(
            os.environ.get(
                "QWEN3_GGUF",
                ROOT / "models" / "Qwen3-4B-Instruct-2507-Q4_K_M.gguf",
            )
        ),
        "port": int(os.environ.get("QWEN3_PORT", "18103")),
    },
}


def call_model_common(client, port, row, max_retries=3):
    """API별 문법 강제 옵션 없이 세 모델에 완전히 같은 요청을 보낸다."""
    payload = {
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": user_prompt(row)
                + '\n\n중요: correction 키는 빈 값이어도 반드시 '
                + '\"correction\":\"\" 형식으로 값을 쓰고 JSON 중괄호를 닫으세요.',
            },
        ],
        "temperature": 0,
        "max_tokens": 256,
        "seed": 42,
    }
    last_error = None
    for attempt in range(1, max_retries + 1):
        started = time.perf_counter()
        try:
            response = client.post(
                f"http://127.0.0.1:{port}/v1/chat/completions", json=payload
            )
            response.raise_for_status()
            raw = response.json()
            content = raw["choices"][0]["message"]["content"]
            parsed = parse_json_content(content)
            parsed.update(
                {
                    "elapsed_seconds": round(time.perf_counter() - started, 4),
                    "prompt_tokens": raw.get("usage", {}).get("prompt_tokens", 0),
                    "completion_tokens": raw.get("usage", {}).get("completion_tokens", 0),
                    "tokens_per_second": raw.get("timings", {}).get(
                        "predicted_per_second", 0
                    ),
                    "raw_response": content,
                    "parse_error": "",
                }
            )
            return parsed
        except Exception as error:
            last_error = error
            if attempt < max_retries:
                time.sleep(attempt * 2)
    return {
        "prediction_label": "",
        "model_feedback": "",
        "model_error_type": "",
        "model_error_span": "",
        "model_correction": "",
        "elapsed_seconds": 0,
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "tokens_per_second": 0,
        "raw_response": "",
        "parse_error": repr(last_error),
    }


def evaluate_model(model_name, config, records):
    if not config["path"].exists():
        raise FileNotFoundError(f"모델 파일이 없습니다: {config['path']}")
    CHECKPOINT_DIR.mkdir(parents=True, exist_ok=True)
    checkpoint_path = CHECKPOINT_DIR / f"{model_name}-common-prompt-v2.jsonl"
    completed = read_checkpoint(checkpoint_path)
    pending = [row for row in records if row["data_id"] not in completed]
    print(
        f"[{model_name}] 전체 {len(records)}, 완료 {len(completed)}, 남음 {len(pending)}",
        flush=True,
    )
    if not pending:
        return

    process, log_file = start_server(model_name, config)
    try:
        with (
            httpx.Client(timeout=180) as client,
            checkpoint_path.open("a", encoding="utf-8") as checkpoint,
        ):
            for number, row in enumerate(pending, start=1):
                result = call_model_common(client, config["port"], row)
                result["execution_mode"] = "llama_server_cpu_q4_k_m_prompt_json"
                output = {**row, "model_name": model_name, **result}
                checkpoint.write(json.dumps(output, ensure_ascii=False) + "\n")
                checkpoint.flush()
                if number == 1 or number % 10 == 0 or number == len(pending):
                    print(
                        f"[{model_name}] {number}/{len(pending)} "
                        f"label={result['prediction_label'] or 'ERROR'} "
                        f"sec={result['elapsed_seconds']:.2f} "
                        f"tps={result['tokens_per_second']:.1f}",
                        flush=True,
                    )
    finally:
        stop_server(process, log_file)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--models", nargs="+", choices=list(MODEL_CONFIGS), default=list(MODEL_CONFIGS)
    )
    parser.add_argument("--limit", type=int, default=0, help="0이면 전체 938문장")
    args = parser.parse_args()
    records = select_records(load_dataset(), args.limit)
    print(
        f"selected={len(records)} "
        f"good={sum(row['gold_label'] == '잘된 문장' for row in records)} "
        f"bad={sum(row['gold_label'] == '잘못된 문장' for row in records)}",
        flush=True,
    )
    for model_name in args.models:
        evaluate_model(model_name, MODEL_CONFIGS[model_name], records)


if __name__ == "__main__":
    main()
