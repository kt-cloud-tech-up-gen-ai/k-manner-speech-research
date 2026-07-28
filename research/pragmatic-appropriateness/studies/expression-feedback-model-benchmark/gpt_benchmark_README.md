# GPT 계열 표현 피드백 모델 3종 벤치마크

로컬 LLM 5종 벤치마크와 동일한 자체 시나리오 100개·전체 발화 938개를
GPT 계열 모델 구성 3종으로 평가한 결과다. 목적은 한국어 대화의 화용
적절성 판정과 표현 피드백 생성 성능을 동일 데이터에서 비교하는 것이다.

## 평가 범위

- 평가 데이터: [`evaluation_dataset.csv`](evaluation_dataset.csv)
- 정답 분포: 잘된 문장 778개, 잘못된 문장 160개
- Positive 클래스: `잘못된 문장`
- 입력 맥락: 장소, 상황, 화자·청자 관계, 기본 말투, 직전 발화
- 모델 구성
  - GPT-5.6 Sol / `medium`
  - GPT-5.6 Terra / `medium`
  - GPT-5.6 Luna / `low`
- 실행 방식: ChatGPT 로그인 기반 Codex CLI, 10개 항목 순차 배치
- 출력 방식: JSON Schema 강제, 문장별 체크포인트 저장
- 정답 라벨과 기준 피드백은 모델 입력에서 제외

> 모델명은 평가 당시 Codex 환경에 표시된 식별자다. 이 실험은 OpenAI API를
> 직접 호출한 벤치마크가 아니며, 동일 모델의 API 제공 여부·가격·동작을
> 보장하지 않는다.

## 주요 결과

| 모델 | Accuracy | 잘못된 문장 Precision | Recall | F1 | 정상 문장 오탐률 | 규칙 기반 피드백 정확도 | 평균 응답시간 |
|---|---:|---:|---:|---:|---:|---:|---:|
| GPT-5.6 Terra / medium | 99.7% | 98.2% | 100.0% | 99.1% | 0.39% | 99.7% | 1.65초 |
| GPT-5.6 Luna / low | 99.7% | 98.2% | 100.0% | 99.1% | 0.39% | 99.4% | 1.74초 |
| GPT-5.6 Sol / medium | 99.6% | 97.6% | 100.0% | 98.8% | 0.51% | 99.3% | 1.94초 |

세 모델 모두 잘못된 문장 160개를 전부 탐지했다. Terra와 Luna는 각각 정상
문장 3개를 잘못된 문장으로 판정했고, Sol은 4개를 잘못 판정했다. 자동 지표와
응답시간을 함께 보면 Terra가 가장 균형적인 1차 후보지만, 사람 평가를 거친
최종 결론은 아니다.

## 산출물

- [`gpt_evaluation_report.md`](gpt_evaluation_report.md): 요약 평가 보고서
- [`gpt_model_metrics.csv`](gpt_model_metrics.csv): 모델별 정량 지표
- [`gpt_detailed_results.csv`](gpt_detailed_results.csv): 3개 모델 × 938문장 상세 결과
- [`run_gpt_benchmark.py`](run_gpt_benchmark.py): 평가 당시 실행 로직 보존본
- [`analyze_gpt_benchmark.py`](analyze_gpt_benchmark.py): 지표·보고서 생성 로직 보존본

## 해석 시 주의사항

- 이번 평가는 외부 공개 데이터셋을 포함하지 않는다.
- 데이터가 정상 문장 778개, 잘못된 문장 160개로 불균형하므로 Accuracy만으로
  모델을 비교하지 않는다.
- 피드백 정확도는 오류 유형·위치·설명·수정문에 대한 문자 n-gram 유사도를
  조합한 자동 보조 지표다. 의미가 같은 다른 표현을 낮게 평가할 수 있다.
- 응답시간은 평가 당시 Codex 실행 환경에서 측정한 상대값이며 API 지연시간과
  동일하지 않다.
- 최종 후보 선정에는 기존 데이터와 겹치지 않는 비공개 문장 200~300개와
  블라인드 사람 평가가 추가로 필요하다.

## 재현 참고

실행하려면 Codex CLI에서 평가 당시 모델 식별자를 사용할 수 있어야 한다.
실행기와 분석기는 저장소에 포함된 CSV를 직접 읽으므로 별도의 비공개 JSONL이나
체크포인트 없이 입력을 재구성하고 공개 결과의 지표를 다시 계산할 수 있다.

```bash
python run_gpt_benchmark.py --dataset-csv evaluation_dataset.csv
python analyze_gpt_benchmark.py \
  --detailed-results gpt_detailed_results.csv \
  --require-complete
```

로컬·GPT 분석기는 공통 [`scoring.py`](scoring.py)를 사용하며, 오류 유형·위치·설명·
수정문의 문자 n-gram 임계값과 빈 값 판정 규칙을 공유한다.
