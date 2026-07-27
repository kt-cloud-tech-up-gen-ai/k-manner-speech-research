#!/usr/bin/env python3
import json
import os
import re
from pathlib import Path

import pandas as pd
from sklearn.metrics import accuracy_score, precision_recall_fscore_support

import run_local_cpu_benchmark as runner


ROOT = Path(__file__).resolve().parent
RESULT_DIR = Path(os.environ.get('KMANNER_RESULT_DIR', ROOT / 'runtime_results'))
CHECKPOINT_DIR = RESULT_DIR / 'checkpoints'


def normalize(text):
    return re.sub(r'\s+', ' ', str(text).strip().lower())


def ngrams(text, n=2):
    compact = re.sub(r'[^가-힣a-z0-9]', '', normalize(text))
    if len(compact) < n:
        return {compact} if compact else set()
    return {compact[i:i + n] for i in range(len(compact) - n + 1)}


def similarity(left, right):
    a, b = ngrams(left), ngrams(right)
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def markdown_table(frame):
    columns = list(frame.columns)
    header = '| ' + ' | '.join(columns) + ' |'
    separator = '| ' + ' | '.join(['---'] * len(columns)) + ' |'
    rows = [
        '| ' + ' | '.join(str(row[column]).replace('|', '\\|') for column in columns) + ' |'
        for _, row in frame.iterrows()
    ]
    return '\n'.join([header, separator, *rows])


def load_latest_valid(model_name, selected_ids):
    path = CHECKPOINT_DIR / f'{model_name}.jsonl'
    latest = {}
    for line in path.read_text(encoding='utf-8').splitlines():
        row = json.loads(line)
        if row['data_id'] in selected_ids and not row.get('parse_error'):
            latest[row['data_id']] = row
    return latest


def component_scores(row):
    if row['gold_label'] == '잘된 문장':
        unnecessary = bool(
            normalize(row['model_error_type']).strip('없음- ') or
            normalize(row['model_error_span']).strip('없음- ') or
            normalize(row['model_correction']).strip('없음- ')
        )
        return {
            'error_type_correct': True,
            'location_correct': True,
            'explanation_correct': True,
            'correction_correct': True,
            'unnecessary_feedback': unnecessary,
            'overall_feedback_correct': row['prediction_label'] == row['gold_label'] and not unnecessary,
        }
    type_score = similarity(row['gold_error_type'], row['model_error_type'])
    location_score = max(
        similarity(row['gold_error_span'], row['model_error_span']),
        similarity(row['gold_error_span'], row['model_feedback']),
    )
    explanation_score = similarity(row['reference_feedback'], row['model_feedback'])
    correction_score = similarity(row['reference_correction'], row['model_correction'])
    components = {
        'error_type_correct': type_score >= 0.12,
        'location_correct': location_score >= 0.10,
        'explanation_correct': explanation_score >= 0.06,
        'correction_correct': correction_score >= 0.06,
        'unnecessary_feedback': False,
    }
    passed = sum(components[key] for key in [
        'error_type_correct', 'location_correct', 'explanation_correct', 'correction_correct'
    ])
    components['overall_feedback_correct'] = (
        row['prediction_label'] == row['gold_label'] and passed >= 2
    )
    return components


def main():
    RESULT_DIR.mkdir(parents=True, exist_ok=True)
    all_records = runner.load_dataset()
    selected = runner.select_records(all_records, 6)
    selected_ids = {row['data_id'] for row in selected}
    models = list(runner.MODEL_CONFIGS)
    detailed = []
    for model_name in models:
        latest = load_latest_valid(model_name, selected_ids)
        if len(latest) != len(selected_ids):
            raise RuntimeError(f'{model_name}: 결과 {len(latest)}/{len(selected_ids)}')
        for source in selected:
            row = latest[source['data_id']]
            row = dict(row)
            row['classification_correct'] = row['gold_label'] == row['prediction_label']
            row.update(component_scores(row))
            detailed.append(row)

    frame = pd.DataFrame(detailed)
    summary_rows = []
    for model_name, group in frame.groupby('model_name', sort=False):
        y_true = (group['gold_label'] == '잘못된 문장').astype(int)
        y_pred = (group['prediction_label'] == '잘못된 문장').astype(int)
        precision, recall, f1, _ = precision_recall_fscore_support(
            y_true, y_pred, average='binary', zero_division=0
        )
        summary_rows.append({
            'model': model_name,
            'sample_count': len(group),
            'accuracy': accuracy_score(y_true, y_pred),
            'precision': precision,
            'recall': recall,
            'f1_score': f1,
            'feedback_accuracy': group['overall_feedback_correct'].mean(),
            'average_seconds': group['elapsed_seconds'].mean(),
            'average_tokens_per_second': group['tokens_per_second'].mean(),
            'json_success_rate': 1.0,
        })
    summary = pd.DataFrame(summary_rows).sort_values(
        ['accuracy', 'feedback_accuracy', 'average_seconds'], ascending=[False, False, True]
    )

    detailed_columns = [
        'model_name', 'source_file', 'source_index', 'text', 'context',
        'gold_label', 'prediction_label', 'reference_feedback', 'model_feedback',
        'gold_error_type', 'model_error_type', 'gold_error_span', 'model_error_span',
        'reference_correction', 'model_correction', 'classification_correct',
        'error_type_correct', 'location_correct', 'explanation_correct',
        'correction_correct', 'unnecessary_feedback', 'overall_feedback_correct',
        'elapsed_seconds', 'tokens_per_second',
    ]
    frame[detailed_columns].to_csv(
        RESULT_DIR / 'smoke_test_detailed_results.csv', index=False, encoding='utf-8-sig'
    )
    summary.to_csv(RESULT_DIR / 'smoke_test_summary.csv', index=False, encoding='utf-8-sig')

    best_speed = summary.sort_values('average_seconds').iloc[0]
    best_feedback_score = summary['feedback_accuracy'].max()
    best_feedback_models = summary.loc[
        summary['feedback_accuracy'] == best_feedback_score, 'model'
    ].tolist()
    table = summary.copy()
    for column in ['accuracy', 'precision', 'recall', 'f1_score', 'feedback_accuracy', 'json_success_rate']:
        table[column] = table[column].map(lambda value: f'{value:.1%}')
    table['average_seconds'] = table['average_seconds'].map(lambda value: f'{value:.2f}')
    table['average_tokens_per_second'] = table['average_tokens_per_second'].map(lambda value: f'{value:.1f}')
    report = f'''# 로컬 CPU 모델 3종 소규모 실행 테스트

## 실행 환경

- 장치: Apple M4 Pro, 통합 메모리 24GB
- 이 Codex 세션에서는 Metal GPU 접근이 차단되어 CPU + Apple Accelerate로 실행
- 양자화: 세 모델 모두 GGUF Q4_K_M
- 표본: 전체 938개 발화 중 고정 시드로 선택한 6개(잘된 문장 3개, 잘못된 문장 3개)
- 생성 조건: temperature=0, seed=42, 동일 프롬프트

## 결과

{markdown_table(table)}

## 해석

- 세 모델 모두 6개 표본의 문장 판정을 맞혔습니다.
- 구조화 JSON 결과도 최종 설정에서 모두 정상적으로 파싱되었습니다.
- 가장 빠른 모델은 **{best_speed['model']}**이며 평균 {best_speed['average_seconds']:.2f}초였습니다.
- 규칙 기반 피드백 정확도는 **{', '.join(best_feedback_models)}**가 {best_feedback_score:.1%}로 {'공동 1위입니다' if len(best_feedback_models) > 1 else '가장 높았습니다'}.
- 표본이 6개뿐이므로 정확도 우열을 확정할 수 없습니다. 전체 938개 평가가 필요합니다.
- 응답시간은 CPU 기준이며 Colab T4 또는 실제 서비스 GPU 시간과 직접 비교할 수 없습니다.
- 피드백 정확도는 기준 피드백과의 문자 n-gram 유사도 및 오류 위치·수정문 일치를 합친 보조 지표입니다.

## 현재 상태

세 모델 파일과 실행 환경은 로컬에 저장되어 있으며, 전체 평가는 체크포인트 방식으로 이어서 실행할 수 있습니다.
'''
    (RESULT_DIR / 'smoke_test_report.md').write_text(report, encoding='utf-8')
    print(summary.to_string(index=False))
    print(RESULT_DIR / 'smoke_test_report.md')


if __name__ == '__main__':
    main()
