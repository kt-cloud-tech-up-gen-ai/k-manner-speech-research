# 한국어 표현 피드백 모델 5종 벤치마크

한국어 대화의 화용 적절성을 판정하고 구체적인 표현 피드백을 생성하는 로컬 LLM 5종을 동일 조건에서 비교한다. 이 연구는 최종 서비스 모델을 확정하기 전, 후보를 2개로 압축하기 위한 1차 평가다.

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
- GGUF Q4_K_M, temperature 0, seed 42, 동일 프롬프트와 JSON 스키마
- Apple M4 Pro CPU 및 Apple Accelerate 환경의 상대 응답속도

### 제외

- 외부 공개 데이터셋 평가
- 블라인드 사람 평가와 LLM-as-a-Judge 의미 평가
- GPU/API 배포 환경의 절대 응답시간
- 모델 가중치와 실행 중간 체크포인트

## 주요 결과

| 순위 | 모델 | Accuracy | 잘못된 문장 F1 | 규칙 기반 피드백 정확도 | 정상 문장 오탐률 | 평균 응답시간 |
|---:|---|---:|---:|---:|---:|---:|
| 1 | Kanana-1.5-8B-Instruct-2505 | 88.8% | 75.3% | 82.7% | 13.5% | 6.74초 |
| 2 | Qwen3-4B-Instruct-2507 | 69.5% | 52.6% | 62.8% | 36.6% | 4.35초 |
| 3 | EXAONE-3.5-7.8B-Instruct | 52.2% | 41.7% | 46.4% | 57.6% | 6.44초 |
| 4 | Gemma-3-4B-IT | 41.4% | 36.8% | 24.4% | 70.7% | 3.65초 |
| 5 | Qwen3.5-4B | 26.1% | 31.6% | 21.2% | 89.1% | 5.60초 |

## 결론

1차 후보는 `Kanana-1.5-8B-Instruct-2505`와 `Qwen3-4B-Instruct-2507`이다. Kanana는 정확도와 피드백 품질에서 크게 앞섰고, Qwen3-4B는 더 빠르지만 정상 문장 오탐이 많았다. 최종 모델은 두 후보를 대상으로 기존 데이터와 겹치지 않는 비공개 문장 200~300개와 블라인드 사람 평가를 추가한 뒤 확정한다.

피드백 정확도는 오류 유형·위치·설명·수정문에 대한 문자 n-gram 유사도를 결합한 자동 보조 지표다. 의미가 같은 다른 표현을 낮게 평가할 수 있으므로 절대적인 사람 평가 점수로 해석하지 않는다.

## 산출물

- [전체 평가 보고서](full_evaluation_report.md)
- [모델별 성능 지표](full_model_metrics.csv)
- [모델 비교표](full_model_comparison.csv)
- [전체 문장별 결과](full_detailed_results.csv)
- [평가 입력 938문장](evaluation_dataset.csv)
- [실제 개수 컨퓨전 매트릭스](confusion_matrices_counts.png)
- [행 기준 정규화 컨퓨전 매트릭스](confusion_matrices_normalized.png)
- [전체 실행기](run_persistent_cli_benchmark.py)
- [서버 방식 및 공통 평가 로직](run_local_cpu_benchmark.py)
- [결과 분석기](analyze_full_five_model_benchmark.py)

## 재현

Python 3.12 이상과 `llama.cpp`의 `llama-completion` 실행 파일 및 각 모델의 GGUF Q4_K_M 가중치가 필요하다.

```bash
python -m pip install -r requirements.txt
export LLAMA_COMPLETION_BIN=/path/to/llama-completion
export KMANNER_ORIGINAL_DIR=/path/to/original-scenarios
export KMANNER_EXPANDED_DIR=/path/to/expanded-scenarios
export QWEN35_GGUF=/path/to/Qwen3.5-4B-Q4_K_M.gguf
export QWEN3_GGUF=/path/to/Qwen3-4B-Instruct-2507-Q4_K_M.gguf
export KANANA_GGUF=/path/to/kanana-1.5-8b-instruct-2505-q4_k_m.gguf
export GEMMA_GGUF=/path/to/gemma-3-4b-it-Q4_K_M.gguf
export EXAONE_GGUF=/path/to/EXAONE-3.5-7.8B-Instruct-Q4_K_M.gguf
python run_persistent_cli_benchmark.py
python analyze_full_five_model_benchmark.py
```

업로드된 실행 코드는 실험 당시 사용한 로직의 보존본이다. 데이터셋·모델·`llama.cpp` 경로는 위 환경변수로 지정한다. 모델 가중치는 라이선스와 용량 문제로 저장소에 포함하지 않는다.
