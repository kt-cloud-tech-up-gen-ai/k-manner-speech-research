# 상위 3개 로컬 모델 동일 `llama-server` 재평가

기존 5개 로컬 모델 벤치마크에서 선별한 후보와 HyperCLOVA를 동일한 HTTP 서버 실행 조건으로 다시 평가한다. 기존 `persistent_cli_cpu` 결과는 보존하며, 두 트랙의 수치를 섞지 않는다.

## 평가 범위

- 데이터: 기존 평가와 동일한 938문장
- 정답 분포: 잘된 문장 778개, 잘못된 문장 160개
- Positive 클래스: `잘못된 문장`
- 모델
  - `Qwen/Qwen3-4B-Instruct-2507`
  - `kakaocorp/kanana-1.5-8b-instruct-2505`
  - `naver-hyperclovax/HyperCLOVAX-SEED-Vision-Instruct-3B`
- 양자화: GGUF Q4_K_M
- 실행기: `llama-server`, CPU, 8 threads, context 4096
- 생성 조건: temperature 0, seed 42, max_tokens 256
- 모든 모델에 동일한 system/user 메시지와 JSON 출력 프롬프트 적용
- API의 `response_format` 및 JSON Schema 강제 기능은 사용하지 않음

## 결과

| 순위 | 모델 | Accuracy | Precision | Recall | 잘못된 문장 F1 | 정상 문장 오탐률 | 평균 응답시간 |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | Qwen3-4B-Instruct-2507 | 86.5% | 55.8% | 98.8% | 71.3% | 16.1% | 3.29초 |
| 2 | Kanana-1.5-8B-Instruct-2505 | 85.7% | 54.4% | 100.0% | 70.5% | 17.2% | 3.93초 |
| 3 | HyperCLOVAX-SEED-Vision-Instruct-3B | 78.7% | 44.4% | 100.0% | 61.5% | 25.7% | 1.71초 |

정확한 오류 탐지와 실행 가능한 수정 피드백의 균형에서는 `Qwen3-4B-Instruct-2507`이 1차 후보이다. Kanana는 오류 Recall이 100%이지만 수정문 필드가 비어 있는 응답이 많았고, HyperCLOVA는 가장 빠르지만 정상 문장 과잉 탐지가 가장 많았다.

HyperCLOVA의 결정론적 JSON 파싱 실패 1건은 제외하지 않고 오답으로 반영했다.

## 기존 결과와의 관계

기존 공개 로컬 결과 932건은 `llama-completion --conversation`을 재사용하는 `persistent_cli_cpu` 방식으로 생성됐고, system 지시문과 평가 문장을 하나의 사용자 프롬프트로 결합했다. 이번 평가는 `llama-server`의 OpenAI 호환 Chat API를 사용해 system/user 역할을 분리하고 문장마다 독립 요청을 보냈다.

Qwen의 Accuracy가 기존 69.5%에서 86.5%로 상승한 핵심 변화는 정상 문장 오탐률이 36.6%에서 16.1%로 감소한 것이다. 같은 938개 ID를 비교하면 기존 오답에서 이번 정답으로 바뀐 항목이 163개, 반대는 4개였다. 따라서 두 결과의 차이는 모델 가중치의 변화가 아니라 실행 인터페이스와 채팅 템플릿 조건의 민감도를 보여준다.

## 산출물

- [`full_evaluation_report.md`](full_evaluation_report.md): 상세 비교와 결론
- [`full_model_metrics.csv`](full_model_metrics.csv): 모델별 전체 지표
- [`full_model_comparison.csv`](full_model_comparison.csv): 종합 순위
- [`full_detailed_results.csv`](full_detailed_results.csv): 총 2,814개 문장별 결과
- [`representative_examples.csv`](representative_examples.csv): 모델별 대표 사례 5개
- [`confusion_matrices_counts.png`](confusion_matrices_counts.png): 실제 개수 혼동행렬
- [`confusion_matrices_normalized.png`](confusion_matrices_normalized.png): 행 기준 정규화 혼동행렬
- [`run_top3_server_benchmark.py`](run_top3_server_benchmark.py): 추론 실행기
- [`analyze_top3_server_benchmark.py`](analyze_top3_server_benchmark.py): 분석 및 보고서 생성기

## 재현

부모 디렉터리의 `requirements.txt`, `evaluation_dataset.csv`, 공통 프롬프트와 채점 코드를 사용한다. 모델 가중치와 런타임 체크포인트는 저장소에 포함하지 않는다.

```bash
cd research/pragmatic-appropriateness/studies/expression-feedback-model-benchmark
python -m pip install -r requirements.txt

export LLAMA_SERVER_BIN=/path/to/llama-server
export QWEN3_GGUF=/path/to/Qwen3-4B-Instruct-2507-Q4_K_M.gguf
export KANANA_GGUF=/path/to/kanana-1.5-8b-instruct-2505-q4_k_m.gguf
export HYPERCLOVAX_GGUF=/path/to/HyperCLOVAX-SEED-Vision-Instruct-3B-Q4_K_M.gguf

python llama-server-top3/run_top3_server_benchmark.py
python llama-server-top3/analyze_top3_server_benchmark.py
```

응답시간은 Apple M4 Pro CPU + Apple Accelerate 환경의 상대값이며 GPU·API 배포 지연시간으로 해석하지 않는다. 규칙 기반 피드백 점수는 문자 n-gram 유사도 기반 보조 지표이므로 최종 모델은 비공개 데이터와 블라인드 사람 평가로 검증해야 한다.
