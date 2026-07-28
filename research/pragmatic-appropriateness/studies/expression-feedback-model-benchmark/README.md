# 한국어 표현 피드백 모델 8종 벤치마크

한국어 대화의 화용 적절성을 판정하고 구체적인 표현 피드백을 생성하는 로컬 LLM 5종과 GPT 계열 3종을 동일한 938문장에서 비교한다. 로컬 모델 평가는 후보를 2개로 압축하기 위한 1차 평가이며, GPT 결과는 같은 데이터와 공통 채점 규칙을 사용한 추가 비교 트랙이다.

## 연구 질문

- 잘못된 문장을 놓치지 않으면서 정상 문장의 과잉 교정을 최소화하는 모델은 무엇인가?
- 판정 정확도, 피드백 유용성, 응답시간을 함께 고려할 때 후속 검증 대상으로 적합한 모델은 무엇인가?

## 범위

### 포함

- 자체 시나리오 100개, 전체 발화 938개
- 정답 분포: 잘된 문장 778개, 잘못된 문장 160개
- Positive 클래스: `잘못된 문장`
- 모델 5종
  - `Qwen/Qwen3.5-4B`
  - `Qwen/Qwen3-4B-Instruct-2507`
  - `kakaocorp/kanana-1.5-8b-instruct-2505`
  - `google/gemma-3-4b-it`
  - `LGAI-EXAONE/EXAONE-3.5-7.8B-Instruct`
- 추가 비교 모델 3종
  - `GPT-5.6 Sol / medium`
  - `GPT-5.6 Terra / medium`
  - `GPT-5.6 Luna / low`
- 로컬 모델: GGUF Q4_K_M, temperature 0, seed 42, 동일 프롬프트와 JSON 스키마
- GPT 계열: ChatGPT 로그인 기반 Codex CLI, 10개 항목 순차 배치, JSON Schema 강제
- Apple M4 Pro CPU 및 Apple Accelerate 환경의 상대 응답속도

### 제외

- 외부 공개 데이터셋 평가
- 블라인드 사람 평가와 LLM-as-a-Judge 의미 평가
- GPU/API 배포 환경의 절대 응답시간
- 모델 가중치와 실행 중간 체크포인트

## 주요 결과

| 모델 | 실행 트랙 | Accuracy | 잘못된 문장 F1 | 규칙 기반 피드백 정확도 | 정상 문장 오탐률 | 평균 응답시간 |
|---|---|---:|---:|---:|---:|---:|
| GPT-5.6 Terra / medium | Codex CLI | 99.7% | 99.1% | 99.7% | 0.39% | 1.65초 |
| GPT-5.6 Luna / low | Codex CLI | 99.7% | 99.1% | 99.4% | 0.39% | 1.74초 |
| GPT-5.6 Sol / medium | Codex CLI | 99.6% | 98.8% | 99.3% | 0.51% | 1.94초 |
| Kanana-1.5-8B-Instruct-2505 | 로컬 CPU | 88.8% | 75.3% | 82.6% | 13.5% | 6.78초 |
| Qwen3-4B-Instruct-2507 | 로컬 CPU | 69.4% | 52.6% | 62.7% | 36.8% | 4.36초 |
| EXAONE-3.5-7.8B-Instruct | 로컬 CPU | 52.2% | 41.7% | 46.5% | 57.6% | 6.43초 |
| Gemma-3-4B-IT | 로컬 CPU | 41.2% | 36.7% | 24.2% | 71.0% | 3.65초 |
| Qwen3.5-4B | 로컬 CPU | 22.7% | 30.6% | 17.9% | 93.2% | 5.55초 |

### 동일 `llama-server` 상위 3개 재평가 결과

| 모델 | 실행 트랙 | Accuracy | 잘못된 문장 F1 | 규칙 기반 피드백 정확도 | 정상 문장 오탐률 | 평균 응답시간 |
|---|---|---:|---:|---:|---:|---:|
| Qwen3-4B-Instruct-2507 | `llama-server` CPU | 86.5% | 71.3% | 78.3% | 16.1% | 3.29초 |
| Kanana-1.5-8B-Instruct-2505 | `llama-server` CPU | 85.7% | 70.5% | 78.5% | 17.2% | 3.93초 |
| HyperCLOVAX-SEED-Vision-Instruct-3B | `llama-server` CPU | 78.7% | 61.5% | 59.6% | 25.7% | 1.71초 |

[상위 3개 동일 서버 재평가의 상세 결과와 재현 코드](llama-server-top3/README.md)

분류·피드백 지표는 동일한 938문장과 [`scoring.py`](scoring.py)의 공통 자동 평가 규칙을 사용했다. 첫 번째 표의 로컬 공개 결과는 `run_persistent_cli_benchmark.py`의 `persistent_cli_cpu` 전용 체크포인트로 생성했고, 두 번째 표는 동일 Chat API 조건의 `llama-server` 재평가 결과다. 실행 인터페이스가 다르므로 두 로컬 트랙의 순위와 응답시간을 직접 합산하지 않는다. 로컬 CPU와 Codex CLI 역시 실행 환경이 다르므로 응답시간은 각 트랙 내부의 참고값이다. GPT 모델명은 평가 당시 Codex 환경의 식별자로, OpenAI API 모델 제공 여부나 API 성능을 뜻하지 않는다.

## 결론

1차 후보는 `Kanana-1.5-8B-Instruct-2505`와 `Qwen3-4B-Instruct-2507`이다. Kanana는 정확도와 피드백 품질에서 크게 앞섰고, Qwen3-4B는 더 빠르지만 정상 문장 오탐이 많았다. 최종 모델은 두 후보를 대상으로 기존 데이터와 겹치지 않는 비공개 문장 200~300개와 블라인드 사람 평가를 추가한 뒤 확정한다.

동일 938문장 자동 평가에서는 GPT 계열 3종이 로컬 5종보다 높은 판정·피드백 지표를 기록했고, GPT 트랙에서는 `GPT-5.6 Terra / medium`이 정확도·피드백 점수·응답시간의 균형이 가장 좋았다. 단, 최종 서비스 모델 결정에는 비공개 문장과 블라인드 사람 평가가 필요하다.

피드백 정확도는 오류 유형·위치·설명·수정문에 대한 문자 n-gram 유사도를 결합한 자동 보조 지표다. 의미가 같은 다른 표현을 낮게 평가할 수 있으므로 절대적인 사람 평가 점수로 해석하지 않는다.

## 후속 상위 3개 동일 서버 재평가

기존 로컬 평가의 `persistent_cli_cpu` 실행 조건과 모델별 인터페이스 차이를 제거하기 위해 Qwen3-4B-Instruct-2507, Kanana-1.5-8B-Instruct-2505, HyperCLOVAX-SEED-Vision-Instruct-3B를 동일 `llama-server` Chat API 조건으로 다시 평가했다.

재평가에서는 Qwen이 Accuracy 86.5%, 잘못된 문장 F1 71.3%로 1위였고, Kanana는 Accuracy 85.7%, F1 70.5%였다. HyperCLOVA는 평균 1.71초로 가장 빨랐지만 정상 문장 오탐률이 25.7%로 가장 높았다. 실행 방식에 따라 Qwen 결과가 크게 달라졌으므로 기존 CLI 트랙과 이번 서버 트랙의 점수를 직접 합산하거나 동일 순위표로 해석하지 않는다.

- [상위 3개 동일 `llama-server` 재평가](llama-server-top3/README.md)
- [재평가 상세 보고서](llama-server-top3/full_evaluation_report.md)
- [재평가 모델 지표](llama-server-top3/full_model_metrics.csv)

## 산출물

- [전체 평가 보고서](full_evaluation_report.md)
- [모델별 성능 지표](full_model_metrics.csv)
- [모델 비교표](full_model_comparison.csv)
- [전체 문장별 결과](full_detailed_results.csv)
- [평가 입력 938문장](evaluation_dataset.csv)
- [실제 개수 컨퓨전 매트릭스](confusion_matrices_counts.png)
- [행 기준 정규화 컨퓨전 매트릭스](confusion_matrices_normalized.png)
- [공통 채점 규칙](scoring.py)
- [공통 채점 테스트](test_scoring.py)
- [실행기 JSON 복구 테스트](test_runner_parsing.py)
- [공개 결과 실행기](run_persistent_cli_benchmark.py)
- [대안 HTTP 서버 실행기](run_local_cpu_benchmark.py)
- [로컬 결과 분석기](analyze_full_five_model_benchmark.py)
- [GPT 3종 평가 설명](gpt_benchmark_README.md)
- [GPT 모델별 성능 지표](gpt_model_metrics.csv)
- [GPT 전체 문장별 결과](gpt_detailed_results.csv)
- [GPT 평가 보고서](gpt_evaluation_report.md)
- [GPT 실행기](run_gpt_benchmark.py)
- [GPT 결과 분석기](analyze_gpt_benchmark.py)

## 재현

Python 3.12 이상과 `llama.cpp`의 `llama-completion` 실행 파일 및 각 모델의 GGUF Q4_K_M 가중치가 필요하다. 입력은 저장소의 `evaluation_dataset.csv`에서 직접 읽으며 비공개 원본 시나리오 디렉터리는 필요하지 않다.

```bash
python -m pip install -r requirements.txt
export LLAMA_COMPLETION_BIN=/path/to/llama-completion
export KMANNER_DATASET_CSV=/path/to/evaluation_dataset.csv
export QWEN35_GGUF=/path/to/Qwen3.5-4B-Q4_K_M.gguf
export QWEN3_GGUF=/path/to/Qwen3-4B-Instruct-2507-Q4_K_M.gguf
export KANANA_GGUF=/path/to/kanana-1.5-8b-instruct-2505-q4_k_m.gguf
export GEMMA_GGUF=/path/to/gemma-3-4b-it-Q4_K_M.gguf
export EXAONE_GGUF=/path/to/EXAONE-3.5-7.8B-Instruct-Q4_K_M.gguf
python run_persistent_cli_benchmark.py
python analyze_full_five_model_benchmark.py
```

GPT 보존 결과는 공개 CSV에서 바로 다시 분석할 수 있다.

```bash
python analyze_gpt_benchmark.py \
  --detailed-results gpt_detailed_results.csv \
  --require-complete
```

업로드된 실행 코드는 실험 당시 사용한 로직의 보존본이다. 모델·`llama.cpp` 경로는 환경변수로 지정하며, 모델 가중치는 라이선스와 용량 문제로 저장소에 포함하지 않는다.
