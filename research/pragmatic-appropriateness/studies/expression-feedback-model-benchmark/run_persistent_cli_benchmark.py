#!/usr/bin/env python3
"""로컬 포트를 쓰지 않고 모델을 한 번만 로드해 전체 벤치마크를 수행한다."""

import argparse
import json
import os
import pty
import re
import select
import subprocess
import termios
import time
from pathlib import Path

from run_local_cpu_benchmark import (
    MODEL_CONFIGS,
    OUTPUT_SCHEMA,
    RESULT_DIR,
    SYSTEM_PROMPT,
    load_dataset,
    parse_json_content,
    select_records,
    user_prompt,
)


ROOT = Path(__file__).resolve().parent
EXECUTION_MODE = "persistent_cli_cpu"
CHECKPOINT_DIR = RESULT_DIR / "checkpoints" / EXECUTION_MODE
LOG_DIR = RESULT_DIR / "logs" / EXECUTION_MODE
CLI_BIN = Path(os.environ.get(
    "LLAMA_COMPLETION_BIN", ROOT / "llama.cpp" / "build" / "bin" / "llama-completion"
))
PROMPT_MARKER = b"\n> "
ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")


class PersistentCli:
    def __init__(self, model_name, model_path):
        self.model_name = model_name
        self.model_path = model_path
        self.process = None
        self.log_file = None
        self.master_fd = None
        self.stdout_buffer = b""

    def start(self):
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        log_path = LOG_DIR / f"{self.model_name.replace('/', '_')}_persistent.log"
        self.log_file = log_path.open("a", encoding="utf-8")
        schema = json.dumps(OUTPUT_SCHEMA, ensure_ascii=False, separators=(",", ":"))
        command = [
            str(CLI_BIN),
            "-m", str(self.model_path),
            "--device", "BLAS",
            "--gpu-layers", "0",
            "--threads", "8",
            "--threads-batch", "8",
            "--ctx-size", "4096",
            "--batch-size", "512",
            # 대화형 모드의 --predict는 프로세스 전체 생성 예산이므로 무제한으로
            # 두고, JSON 스키마 및 EOG가 각 응답의 종료를 제어하게 한다.
            "--predict", "-1",
            "--temperature", "0",
            "--seed", "42",
            "--conversation",
            "--interactive-first",
            "--simple-io",
            "--reasoning", "off",
            "--jinja",
            "--no-warmup",
            "--log-colors", "off",
            "--json-schema", schema,
        ]
        master_fd, slave_fd = pty.openpty()
        terminal_attrs = termios.tcgetattr(slave_fd)
        # 긴 한국어 프롬프트가 PTY의 canonical line limit에서 잘리지 않도록
        # 비정규(raw-line) 입력으로 두고, 개행은 애플리케이션이 직접 읽게 한다.
        terminal_attrs[3] &= ~(termios.ECHO | termios.ECHONL | termios.ICANON)
        terminal_attrs[6][termios.VMIN] = 1
        terminal_attrs[6][termios.VTIME] = 0
        termios.tcsetattr(slave_fd, termios.TCSANOW, terminal_attrs)
        self.process = subprocess.Popen(
            command,
            stdin=slave_fd,
            stdout=slave_fd,
            stderr=self.log_file,
            close_fds=True,
        )
        os.close(slave_fd)
        self.master_fd = master_fd
        self.stdout_buffer = b""
        self._read_until_prompt(timeout=180)

    def stop(self):
        if self.process is not None and self.process.poll() is None:
            try:
                self._write_line("/exit")
                self.process.wait(timeout=15)
            except Exception:
                self.process.terminate()
                try:
                    self.process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait(timeout=5)
        if self.log_file is not None:
            self.log_file.close()
        if self.master_fd is not None:
            try:
                os.close(self.master_fd)
            except OSError:
                pass
        self.process = None
        self.log_file = None
        self.master_fd = None
        self.stdout_buffer = b""

    def restart(self):
        self.stop()
        self.start()

    def _write_line(self, text):
        if self.process is None or self.process.poll() is not None:
            raise RuntimeError("모델 프로세스가 실행 중이 아닙니다.")
        if self.master_fd is None:
            raise RuntimeError("모델 PTY가 없습니다.")
        os.write(self.master_fd, text.encode("utf-8") + b"\n")

    def _read_until_prompt(self, timeout):
        if self.process is None or self.master_fd is None:
            raise RuntimeError("모델 프로세스가 없습니다.")
        deadline = time.monotonic() + timeout
        fd = self.master_fd
        while True:
            marker_index = self.stdout_buffer.find(PROMPT_MARKER)
            if marker_index >= 0:
                content = self.stdout_buffer[:marker_index]
                self.stdout_buffer = self.stdout_buffer[marker_index + len(PROMPT_MARKER):]
                return ANSI_RE.sub("", content.decode("utf-8", errors="replace")).strip()
            if self.process.poll() is not None:
                # 컨텍스트 한도 등으로 CLI가 프롬프트를 다시 표시하지 못하고
                # 종료돼도, 이미 완성된 첫 JSON 객체가 있으면 복구할 수 있게
                # PTY에 남은 stdout까지 비운 뒤 분석기로 넘긴다.
                while True:
                    readable, _, _ = select.select([fd], [], [], 0)
                    if not readable:
                        break
                    try:
                        chunk = os.read(fd, 65536)
                    except OSError:
                        break
                    if not chunk:
                        break
                    self.stdout_buffer += chunk
                if self.stdout_buffer:
                    content = self.stdout_buffer
                    self.stdout_buffer = b""
                    return ANSI_RE.sub(
                        "", content.decode("utf-8", errors="replace")
                    ).strip()
                raise RuntimeError(f"모델 프로세스가 종료되었습니다: {self.process.returncode}")
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(f"{self.model_name} 응답 대기 시간 초과")
            readable, _, _ = select.select([fd], [], [], min(remaining, 2.0))
            if readable:
                chunk = os.read(fd, 65536)
                if not chunk:
                    raise RuntimeError("모델 stdout이 닫혔습니다.")
                self.stdout_buffer += chunk

    def clear(self):
        self._write_line("/clear")
        self._read_until_prompt(timeout=30)

    def ask(self, row, max_retries=2):
        last_error = None
        last_raw = ""
        # Gemma 계열 템플릿은 system 역할을 별도 턴으로 넣으면 user/user 역할
        # 충돌이 날 수 있어, 공통 지시문을 매 독립 사용자 프롬프트에 포함한다.
        compact_prompt = " ".join(f"{SYSTEM_PROMPT}\n\n{user_prompt(row)}".splitlines())
        for attempt in range(1, max_retries + 1):
            started = time.perf_counter()
            try:
                self._write_line(compact_prompt)
                raw = self._read_until_prompt(timeout=240)
                last_raw = raw
                elapsed = time.perf_counter() - started
                parsed = parse_json_content(raw)
                if self.process is not None and self.process.poll() is None:
                    self.clear()
                else:
                    self.restart()
                parsed.update({
                    "elapsed_seconds": round(elapsed, 4),
                    "wall_seconds": round(elapsed, 4),
                    "model_load_seconds": 0,
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "tokens_per_second": 0,
                    "raw_response": raw,
                    "parse_error": "",
                    "execution_mode": EXECUTION_MODE,
                })
                return parsed
            except Exception as error:
                last_error = error
                try:
                    self.restart()
                except Exception as restart_error:
                    last_error = RuntimeError(f"{error!r}; 재시작 실패: {restart_error!r}")
                if attempt < max_retries:
                    time.sleep(attempt)
        return {
            "prediction_label": "",
            "model_feedback": "",
            "model_error_type": "",
            "model_error_span": "",
            "model_correction": "",
            "elapsed_seconds": 0,
            "wall_seconds": 0,
            "model_load_seconds": 0,
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "tokens_per_second": 0,
            "raw_response": last_raw,
            "parse_error": repr(last_error),
            "execution_mode": EXECUTION_MODE,
        }


def read_completed(checkpoint_path):
    completed = {}
    if not checkpoint_path.exists():
        return completed
    for line in checkpoint_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        if (
            not item.get("parse_error")
            and item.get("execution_mode") == EXECUTION_MODE
        ):
            completed[item["data_id"]] = item
    return completed


def evaluate(model_name, records):
    config = MODEL_CONFIGS[model_name]
    model_path = config["path"]
    if not model_path.exists():
        raise FileNotFoundError(f"모델 파일이 없습니다: {model_path}")
    CHECKPOINT_DIR.mkdir(parents=True, exist_ok=True)
    checkpoint_path = CHECKPOINT_DIR / f"{model_name.replace('/', '_')}.jsonl"
    completed = read_completed(checkpoint_path)
    pending = [row for row in records if row["data_id"] not in completed]
    print(
        f"[{model_name}] 전체 {len(records)}, 완료 {len(completed)}, 남음 {len(pending)}",
        flush=True,
    )
    if not pending:
        return
    runner = PersistentCli(model_name, model_path)
    runner.start()
    try:
        with checkpoint_path.open("a", encoding="utf-8") as checkpoint:
            for number, row in enumerate(pending, start=1):
                result = runner.ask(row)
                output = {**row, "model_name": model_name, **result}
                checkpoint.write(json.dumps(output, ensure_ascii=False) + "\n")
                checkpoint.flush()
                if number == 1 or number % 10 == 0 or number == len(pending):
                    print(
                        f"[{model_name}] {number}/{len(pending)} "
                        f"label={result['prediction_label'] or 'ERROR'} "
                        f"sec={result['elapsed_seconds']:.2f}",
                        flush=True,
                    )
    finally:
        runner.stop()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--models", nargs="+", choices=list(MODEL_CONFIGS), default=list(MODEL_CONFIGS))
    parser.add_argument("--limit", type=int, default=0, help="0이면 전체 데이터")
    args = parser.parse_args()
    if not CLI_BIN.exists():
        raise FileNotFoundError(f"llama-completion이 없습니다: {CLI_BIN}")
    records = select_records(load_dataset(), args.limit)
    print(
        f"selected={len(records)} "
        f"good={sum(r['gold_label'] == '잘된 문장' for r in records)} "
        f"bad={sum(r['gold_label'] == '잘못된 문장' for r in records)}",
        flush=True,
    )
    for model_name in args.models:
        evaluate(model_name, records)


if __name__ == "__main__":
    main()
