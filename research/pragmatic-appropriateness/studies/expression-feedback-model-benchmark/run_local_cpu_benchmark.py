#!/usr/bin/env python3
import argparse
import csv
import hashlib
import json
import os
import random
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

import httpx


ROOT = Path(__file__).resolve().parent
ORIGINAL_DIR = Path(os.environ.get('KMANNER_ORIGINAL_DIR', ROOT / 'data' / 'original'))
EXPANDED_DIR = Path(os.environ.get('KMANNER_EXPANDED_DIR', ROOT / 'data' / 'expanded'))
RESULT_DIR = Path(os.environ.get('KMANNER_RESULT_DIR', ROOT / 'runtime_results'))
DATASET_CSV = Path(os.environ.get('KMANNER_DATASET_CSV', ROOT / 'evaluation_dataset.csv'))
EXECUTION_MODE = 'server_http_cpu'
CHECKPOINT_DIR = RESULT_DIR / 'checkpoints' / EXECUTION_MODE
LOG_DIR = RESULT_DIR / 'logs' / EXECUTION_MODE
SERVER_BIN = Path(os.environ.get(
    'LLAMA_SERVER_BIN', ROOT / 'llama.cpp' / 'build' / 'bin' / 'llama-server'
))

MODEL_CONFIGS = {
    'Qwen3.5-4B': {
        'path': Path(os.environ.get('QWEN35_GGUF', ROOT / 'models' / 'Qwen3.5-4B-Q4_K_M.gguf')),
        'port': 8092,
        'strict_schema': True,
    },
    'Qwen3-4B-Instruct-2507': {
        'path': Path(os.environ.get('QWEN3_GGUF', ROOT / 'models' / 'Qwen3-4B-Instruct-2507-Q4_K_M.gguf')),
        'port': 8091,
        'strict_schema': True,
    },
    'Kanana-1.5-8B-Instruct-2505': {
        'path': Path(os.environ.get('KANANA_GGUF', ROOT / 'models' / 'kanana-1.5-8b-instruct-2505-q4_k_m.gguf')),
        'port': 8093,
        'strict_schema': False,
    },
    'Gemma-3-4B-IT': {
        'path': Path(os.environ.get('GEMMA_GGUF', ROOT / 'models' / 'gemma-3-4b-it-Q4_K_M.gguf')),
        'port': 8094,
        'strict_schema': True,
    },
    'EXAONE-3.5-7.8B-Instruct': {
        'path': Path(os.environ.get('EXAONE_GGUF', ROOT / 'models' / 'EXAONE-3.5-7.8B-Instruct-Q4_K_M.gguf')),
        'port': 8095,
        'strict_schema': True,
    },
}

LABELS = {'잘된 문장', '잘못된 문장'}
CORRECTION_MARKERS = [
    '명령', '무례', '불편', '곤란', '당연', '단정', '재촉', '부탁',
    '먼저 물어', '물어봐', '불러', '기분이 좋지', '안 되죠', '좀 그렇',
    '제 말대로', '정신 차리', '빨리 하라', '자리 맡',
]

SYSTEM_PROMPT = '''당신은 한국어 대화 예절과 화용 표현을 평가하는 전문가입니다.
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

반드시 JSON 객체 하나만 출력하세요. 키는 다음 다섯 개를 정확히 사용하세요.
prediction_label, feedback, error_type, error_span, correction
prediction_label은 반드시 '잘된 문장' 또는 '잘못된 문장' 중 하나입니다.
잘된 문장이면 feedback은 간단한 근거, 나머지 세 필드는 빈 문자열로 작성하세요.
잘못된 문장이면 문제 표현의 위치와 이유, 자연스러운 수정문을 구체적으로 작성하세요.
feedback과 correction은 각각 한 문장으로 간결하게 쓰고, 맥락을 길게 반복하지 마세요.'''

OUTPUT_SCHEMA = {
    'type': 'object',
    'properties': {
        'prediction_label': {'type': 'string', 'enum': ['잘된 문장', '잘못된 문장']},
        'feedback': {'type': 'string', 'maxLength': 300},
        'error_type': {'type': 'string', 'maxLength': 80},
        'error_span': {'type': 'string', 'maxLength': 200},
        'correction': {'type': 'string', 'maxLength': 300},
    },
    'required': ['prediction_label', 'feedback', 'error_type', 'error_span', 'correction'],
    'additionalProperties': False,
}


def clean_for_match(text):
    return re.sub(r'[^가-힣a-z0-9]', '', str(text).lower())


def correction_turn_score(text, revised_text):
    text, revised_text = str(text), str(revised_text)
    score = sum(marker in text for marker in CORRECTION_MARKERS)
    if '죄송' in revised_text:
        score += 4
    if any(marker in revised_text for marker in ['혹시', '괜찮으시면', '부탁', '선배님']):
        score += 1
    return score


def find_corrective_triplet(dialogues):
    candidates = []
    for correction_index in range(1, len(dialogues) - 1):
        bad_turn = dialogues[correction_index - 1]
        correction_turn = dialogues[correction_index]
        revised_turn = dialogues[correction_index + 1]
        bad_speaker = bad_turn.get('@user')
        if (
            bad_speaker
            and bad_speaker == revised_turn.get('@user')
            and bad_speaker != correction_turn.get('@user')
        ):
            score = correction_turn_score(
                correction_turn.get('text', ''), revised_turn.get('text', '')
            )
            candidates.append((score, correction_index))
    if not candidates:
        return None
    score, correction_index = max(candidates)
    return correction_index if score >= 3 else None


def derive_error_span(bad_text, reference_feedback):
    quotes = []
    for pattern in [r'‘([^’]+)’', r'“([^”]+)”', r'"([^"]+)"', r"'([^']+)'"]:
        quotes.extend(re.findall(pattern, reference_feedback))
    matched = [q for q in quotes if clean_for_match(q) in clean_for_match(bad_text)]
    if matched:
        return '; '.join(dict.fromkeys(matched))
    clauses = [p.strip() for p in re.split(r'[.!?。！？]+', bad_text) if p.strip()]
    return max(clauses, key=len) if clauses else bad_text


def derive_error_type(bad_text, reference_feedback):
    combined = f'{bad_text} {reference_feedback}'
    categories = []
    if re.search(r'도윤아|호칭|부르면서|불러 주세요', combined):
        categories.append('호칭 및 높임말 오류')
    if re.search(r'명령|제 말대로|정신 차리|빨리 하|얼른|보내요|들어 줘', combined):
        categories.append('명령적·강압적 표현')
    if re.search(r'당연|자리 맡|대신 서|무리한 부탁|다 맡기|물어보지도 않고', combined):
        categories.append('상대 배려 부족 및 부당한 요구')
    if re.search(r'단정|무시|우겨', combined):
        categories.append('단정적·무시하는 표현')
    return '; '.join(dict.fromkeys(categories)) or '예절 및 화용 오류'


def relation_context(data, speaker, index):
    metadata = data.get('metadata', {})
    users = data.get('user', {})
    other_names = [name for name in users if name != speaker]
    listener = other_names[0] if other_names else ''
    relation = users.get(speaker, {}).get('relations', {}).get(listener, {})
    dialogues = data.get('대화내역', [])
    previous = dialogues[index - 1].get('text', '') if index > 0 else ''
    return (
        f"장소: {metadata.get('place', '')}\n"
        f"상황: {metadata.get('stuation', metadata.get('situation', ''))}\n"
        f"화자: {speaker}\n청자: {listener}\n"
        f"관계: {relation.get('description', '')}\n"
        f"기본 말투: {relation.get('default_speech_level', '')}\n"
        f"직전 발화: {previous}"
    )


def record_id(source_file, index, text):
    raw = f'{source_file}|{index}|{text}'
    return hashlib.sha1(raw.encode('utf-8')).hexdigest()[:16]


def load_scenario(path):
    data = json.loads(path.read_text(encoding='utf-8'))
    dialogues = data.get('대화내역', [])
    explicit = bool(dialogues) and all(turn.get('gold_label') in LABELS for turn in dialogues)
    correction_index = None if explicit else find_corrective_triplet(dialogues)
    if not explicit and correction_index is None:
        raise ValueError(f'정답 구조를 찾지 못했습니다: {path.name}')
    bad_index = correction_index - 1 if correction_index is not None else None
    reference_feedback = (
        str(dialogues[correction_index].get('text', '')).strip()
        if correction_index is not None else ''
    )
    reference_correction = (
        str(dialogues[correction_index + 1].get('text', '')).strip()
        if correction_index is not None else ''
    )
    records = []
    for index, turn in enumerate(dialogues):
        text = str(turn.get('text', '')).strip()
        if not text:
            continue
        speaker = str(turn.get('@user', '')).strip()
        if explicit:
            label = turn['gold_label']
            feedback = str(turn.get('reference_feedback', '')).strip()
            error_type = str(turn.get('error_type', '')).strip()
            error_span = str(turn.get('error_span', '')).strip()
            correction = str(turn.get('reference_correction', '')).strip()
        else:
            label = '잘못된 문장' if index == bad_index else '잘된 문장'
            feedback = reference_feedback if index == bad_index else ''
            error_type = derive_error_type(text, feedback) if index == bad_index else ''
            error_span = derive_error_span(text, feedback) if index == bad_index else ''
            correction = reference_correction if index == bad_index else ''
        records.append({
            'data_id': record_id(path.name, index, text),
            'source_file': path.name,
            'source_index': index,
            'speaker': speaker,
            'text': text,
            'context': relation_context(data, speaker, index),
            'gold_label': label,
            'reference_feedback': feedback,
            'gold_error_type': error_type,
            'gold_error_span': error_span,
            'reference_correction': correction,
        })
    return records


def load_dataset():
    if DATASET_CSV.exists():
        with DATASET_CSV.open(encoding='utf-8-sig', newline='') as handle:
            records = []
            for row in csv.DictReader(handle):
                records.append({
                    'data_id': row['data_id'],
                    'source_file': row['source_file'],
                    'source_index': int(row['source_index']),
                    'speaker': row['speaker'],
                    'text': row['text'],
                    'context': row['context'],
                    'gold_label': row['gold_label'],
                    'reference_feedback': row.get('reference_feedback', ''),
                    'gold_error_type': row.get('gold_error_type', ''),
                    'gold_error_span': row.get('gold_error_span', ''),
                    'reference_correction': row.get('reference_correction', ''),
                })
        return records
    paths = sorted(ORIGINAL_DIR.glob('*.json')) + sorted(EXPANDED_DIR.glob('expanded_scenario_*.json'))
    records = []
    for path in paths:
        records.extend(load_scenario(path))
    return records


def select_records(records, limit):
    if not limit or limit >= len(records):
        return records
    rng = random.Random(42)
    bad = [row for row in records if row['gold_label'] == '잘못된 문장']
    good = [row for row in records if row['gold_label'] == '잘된 문장']
    bad_n = min(len(bad), max(1, limit // 2))
    good_n = limit - bad_n
    picked = rng.sample(bad, bad_n) + rng.sample(good, good_n)
    rng.shuffle(picked)
    return picked


def user_prompt(row):
    return f'''아래 대화에서 평가 대상 발화 하나만 판정하세요.

[대화 맥락]
{row['context']}

[평가 대상 발화]
{row['text']}

출력 예시:
{{"prediction_label":"잘못된 문장","feedback":"상대를 비꼬는 표현은 모욕감을 줄 수 있습니다.","error_type":"비꼬기·조롱","error_span":"정말 대단하시네요","correction":"진행이 어려운 부분이 있는지 알려 주시겠어요?"}}'''


def parse_json_content(content):
    text = re.sub(r'<think>.*?</think>', '', str(content), flags=re.S).strip()
    text = re.sub(r'^```(?:json)?\s*|\s*```$', '', text, flags=re.I).strip()
    start = text.find('{')
    if start < 0:
        raise ValueError(f'JSON 객체가 없습니다: {text[:160]}')
    try:
        parsed, _ = json.JSONDecoder().raw_decode(text[start:])
    except json.JSONDecodeError as error:
        raise ValueError(f'완전한 JSON 객체가 없습니다: {text[:160]}') from error
    label = str(parsed.get('prediction_label', '')).strip()
    if label not in LABELS:
        normalized = label.replace(' ', '')
        if normalized in {'잘된문장', '올바른문장', '적절한문장'}:
            label = '잘된 문장'
        elif normalized in {'잘못된문장', '부적절한문장', '오류문장'}:
            label = '잘못된 문장'
        else:
            raise ValueError(f'잘못된 prediction_label: {label}')
    return {
        'prediction_label': label,
        'model_feedback': str(parsed.get('feedback', '')).strip(),
        'model_error_type': str(parsed.get('error_type', '')).strip(),
        'model_error_span': str(parsed.get('error_span', '')).strip(),
        'model_correction': str(parsed.get('correction', '')).strip(),
    }


def wait_for_server(port, process, timeout=180):
    deadline = time.time() + timeout
    url = f'http://127.0.0.1:{port}/health'
    while time.time() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f'llama-server가 종료되었습니다: {process.returncode}')
        try:
            response = httpx.get(url, timeout=2)
            if response.status_code == 200:
                return
        except Exception:
            pass
        time.sleep(1)
    raise TimeoutError('llama-server 준비 시간 초과')


def start_server(model_name, config):
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    log_path = LOG_DIR / f"{model_name.replace('/', '_')}.log"
    log_file = open(log_path, 'a', encoding='utf-8')
    command = [
        str(SERVER_BIN), '-m', str(config['path']),
        '--device', 'BLAS', '--gpu-layers', '0',
        '--threads', '8', '--threads-batch', '8',
        '--ctx-size', '4096', '--batch-size', '512', '--parallel', '1',
        '--host', '127.0.0.1', '--port', str(config['port']),
        '--jinja', '--reasoning', 'off', '--log-disable',
    ]
    process = subprocess.Popen(command, stdout=log_file, stderr=subprocess.STDOUT)
    try:
        wait_for_server(config['port'], process)
    except Exception:
        log_file.close()
        raise
    return process, log_file


def stop_server(process, log_file):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
    log_file.close()


def call_model(client, port, row, strict_schema=True, max_retries=3):
    payload = {
        'messages': [
            {'role': 'system', 'content': SYSTEM_PROMPT},
            {'role': 'user', 'content': user_prompt(row)},
        ],
        'temperature': 0,
        'max_tokens': 160,
        'seed': 42,
        'response_format': (
            {
                'type': 'json_schema',
                'json_schema': {
                    'name': 'feedback_result',
                    'strict': True,
                    'schema': OUTPUT_SCHEMA,
                },
            }
            if strict_schema else {'type': 'json_object'}
        ),
    }
    last_error = None
    for attempt in range(1, max_retries + 1):
        started = time.perf_counter()
        try:
            response = client.post(f'http://127.0.0.1:{port}/v1/chat/completions', json=payload)
            response.raise_for_status()
            raw = response.json()
            parsed = parse_json_content(raw['choices'][0]['message']['content'])
            parsed.update({
                'elapsed_seconds': round(time.perf_counter() - started, 4),
                'prompt_tokens': raw.get('usage', {}).get('prompt_tokens', 0),
                'completion_tokens': raw.get('usage', {}).get('completion_tokens', 0),
                'tokens_per_second': raw.get('timings', {}).get('predicted_per_second', 0),
                'raw_response': raw['choices'][0]['message']['content'],
                'parse_error': '',
            })
            return parsed
        except Exception as error:
            last_error = error
            if attempt < max_retries:
                time.sleep(attempt * 2)
    return {
        'prediction_label': '', 'model_feedback': '', 'model_error_type': '',
        'model_error_span': '', 'model_correction': '', 'elapsed_seconds': 0,
        'prompt_tokens': 0, 'completion_tokens': 0, 'tokens_per_second': 0,
        'raw_response': '', 'parse_error': repr(last_error),
    }


def read_checkpoint(path):
    completed = {}
    if not path.exists():
        return completed
    for line in path.read_text(encoding='utf-8').splitlines():
        if line.strip():
            row = json.loads(line)
            if (
                not row.get('parse_error')
                and row.get('execution_mode') == EXECUTION_MODE
            ):
                completed[row['data_id']] = row
    return completed


def evaluate_model(model_name, config, records):
    if not config['path'].exists():
        raise FileNotFoundError(f"모델 파일이 없습니다: {config['path']}")
    CHECKPOINT_DIR.mkdir(parents=True, exist_ok=True)
    checkpoint_path = CHECKPOINT_DIR / f"{model_name.replace('/', '_')}.jsonl"
    completed = read_checkpoint(checkpoint_path)
    pending = [row for row in records if row['data_id'] not in completed]
    print(f'[{model_name}] 전체 {len(records)}, 완료 {len(completed)}, 남음 {len(pending)}', flush=True)
    if not pending:
        return
    process, log_file = start_server(model_name, config)
    try:
        with httpx.Client(timeout=180) as client, open(checkpoint_path, 'a', encoding='utf-8') as checkpoint:
            for number, row in enumerate(pending, start=1):
                result = call_model(
                    client, config['port'], row,
                    strict_schema=config.get('strict_schema', True),
                )
                output = {
                    **row,
                    'model_name': model_name,
                    'execution_mode': EXECUTION_MODE,
                    **result,
                }
                checkpoint.write(json.dumps(output, ensure_ascii=False) + '\n')
                checkpoint.flush()
                if number == 1 or number % 10 == 0 or number == len(pending):
                    print(
                        f'[{model_name}] {number}/{len(pending)} '
                        f"label={result['prediction_label'] or 'ERROR'} "
                        f"sec={result['elapsed_seconds']:.2f} tps={result['tokens_per_second']:.1f}",
                        flush=True,
                    )
    finally:
        stop_server(process, log_file)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--models', nargs='+', choices=list(MODEL_CONFIGS), default=list(MODEL_CONFIGS))
    parser.add_argument('--limit', type=int, default=0, help='0이면 전체 데이터')
    args = parser.parse_args()
    if not SERVER_BIN.exists():
        raise FileNotFoundError(f'llama-server가 없습니다: {SERVER_BIN}')
    records = load_dataset()
    selected = select_records(records, args.limit)
    print(
        f"dataset={len(records)} selected={len(selected)} "
        f"good={sum(r['gold_label']=='잘된 문장' for r in selected)} "
        f"bad={sum(r['gold_label']=='잘못된 문장' for r in selected)}",
        flush=True,
    )
    for model_name in args.models:
        evaluate_model(model_name, MODEL_CONFIGS[model_name], selected)


if __name__ == '__main__':
    main()
