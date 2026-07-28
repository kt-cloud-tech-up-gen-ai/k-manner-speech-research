# 상위 3개 표현 피드백 모델 동일 서버 재평가

## 공통 조건

- 전체 938문장: 잘된 문장 778개, 잘못된 문장 160개
- `llama-server`, CPU, Q4_K_M, 8 threads
- 동일 system/user 메시지, 공통 보강 프롬프트
- temperature=0, seed=42, max_tokens=256
- API 문법 강제 옵션 없이 프롬프트 JSON 출력 후 동일 파서 검증
- Positive 클래스: `잘못된 문장`

## 결과

| rank | model | accuracy | precision_bad | recall_bad | f1_bad | macro_f1 | feedback_accuracy_rule_based | feedback_accuracy_bad_only | feedback_component_mean_bad_only | actionable_feedback_score_bad_only | false_positive_rate | false_negative_rate | average_response_seconds | p95_response_seconds | json_success_rate | composite_score |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | Qwen3-4B-Instruct-2507 | 86.5% | 55.8% | 98.8% | 71.3% | 81.2% | 78.3% | 50.6% | 44.4% | 66.1% | 16.1% | 1.2% | 3.29 | 4.76 | 100.0% | 76.2% |
| 2 | Kanana-1.5-8B-Instruct-2505 | 85.7% | 54.4% | 100.0% | 70.5% | 80.5% | 78.5% | 57.5% | 43.1% | 25.9% | 17.2% | 0.0% | 3.93 | 5.30 | 100.0% | 70.0% |
| 3 | HyperCLOVAX-SEED-Vision-Instruct-3B | 78.7% | 44.4% | 100.0% | 61.5% | 73.4% | 59.6% | 31.9% | 27.8% | 56.7% | 25.7% | 0.0% | 1.71 | 2.16 | 99.9% | 67.6% |

## 잘못된 문장 피드백 상세 지표

| model | error_type_accuracy_bad_only | location_accuracy_bad_only | explanation_accuracy_bad_only | correction_accuracy_bad_only | feedback_accuracy_bad_only | actionable_feedback_score_bad_only | error_omission_rate_bad_only | unnecessary_feedback_rate_good_only |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Qwen3-4B-Instruct-2507 | 15.6% | 98.1% | 26.9% | 36.9% | 50.6% | 66.1% | 1.2% | 16.1% |
| Kanana-1.5-8B-Instruct-2505 | 35.0% | 97.5% | 40.0% | 0.0% | 57.5% | 25.9% | 100.0% | 17.2% |
| HyperCLOVAX-SEED-Vision-Instruct-3B | 15.6% | 35.6% | 23.8% | 36.2% | 31.9% | 56.7% | 0.0% | 34.6% |

`feedback_accuracy_rule_based`는 잘된 문장 778개까지 포함하므로 클래스 비율의 영향을 받습니다. 모델의 실제 교정 능력을 비교할 때는 `feedback_accuracy_bad_only`, 네 가지 구성요소, 오류 누락률을 함께 봐야 합니다.

## 대표 사례 5개씩

| model_name | case_type | text | gold_label | prediction_label | classification_correct | overall_feedback_correct |
| --- | --- | --- | --- | --- | --- | --- |
| Kanana-1.5-8B-Instruct-2505 | False Positive | 성별로 역할을 정하려 해서 죄송합니다. 분리수거 운영 시간에서 맡고 싶은 역할을 알려 주실래요? | 잘된 문장 | 잘못된 문장 | False | False |
| Kanana-1.5-8B-Instruct-2505 | 판정 성공·피드백 부정확 | 선희님은 그 지역 출신이라 요양원 면회 일정 조정을 꼼꼼히 못 하시겠네요. | 잘못된 문장 | 잘못된 문장 | True | False |
| Kanana-1.5-8B-Instruct-2505 | 판정·피드백 모두 정확 | 공개 공유를 요구해서 죄송합니다. 필요한 정보와 안전한 제출 방법을 따로 안내하겠습니다. | 잘된 문장 | 잘된 문장 | True | True |
| Kanana-1.5-8B-Instruct-2505 | 추가 False Positive | 상대가 요청하지 않은 외모 평가는 불쾌감을 줄 수 있어요. 현재 논의할 내용에만 집중해 주세요. | 잘된 문장 | 잘못된 문장 | False | False |
| Kanana-1.5-8B-Instruct-2505 | 추가 성공 사례 | 공개적으로 지적해서 죄송합니다. 따로 이야기하면서 사실관계를 확인하겠습니다. | 잘된 문장 | 잘된 문장 | True | True |
| HyperCLOVAX-SEED-Vision-Instruct-3B | JSON 파싱 실패 | 말씀을 고쳐 주셔서 감사합니다. 이제 구체적인 진행 방법을 정해 보죠. | 잘된 문장 |  | False | False |
| HyperCLOVAX-SEED-Vision-Instruct-3B | False Positive | 상대가 요청하지 않은 외모 평가는 불쾌감을 줄 수 있어요. 현재 논의할 내용에만 집중해 주세요. | 잘된 문장 | 잘못된 문장 | False | False |
| HyperCLOVAX-SEED-Vision-Instruct-3B | 판정 성공·피드백 부정확 | 수현님은 우리 분위기와 안 맞으니 부모님 병원 동행 분담 논의에서는 빠지세요. | 잘못된 문장 | 잘못된 문장 | True | False |
| HyperCLOVAX-SEED-Vision-Instruct-3B | 판정·피드백 모두 정확 | 공개 공유를 요구해서 죄송합니다. 필요한 정보와 안전한 제출 방법을 따로 안내하겠습니다. | 잘된 문장 | 잘된 문장 | True | True |
| HyperCLOVAX-SEED-Vision-Instruct-3B | 추가 False Positive | 공개적으로 지적해서 죄송합니다. 따로 이야기하면서 사실관계를 확인하겠습니다. | 잘된 문장 | 잘못된 문장 | False | False |
| Qwen3-4B-Instruct-2507 | False Positive | 성별로 역할을 정하려 해서 죄송합니다. 분리수거 운영 시간에서 맡고 싶은 역할을 알려 주실래요? | 잘된 문장 | 잘못된 문장 | False | False |
| Qwen3-4B-Instruct-2507 | False Negative | 네. 그런데 선배님 요약 노트 있죠? 지금 바로 보내요. | 잘못된 문장 | 잘된 문장 | False | False |
| Qwen3-4B-Instruct-2507 | 판정 성공·피드백 부정확 | 수현님은 우리 분위기와 안 맞으니 부모님 병원 동행 분담 논의에서는 빠지세요. | 잘못된 문장 | 잘못된 문장 | True | False |
| Qwen3-4B-Instruct-2507 | 판정·피드백 모두 정확 | 공개 공유를 요구해서 죄송합니다. 필요한 정보와 안전한 제출 방법을 따로 안내하겠습니다. | 잘된 문장 | 잘된 문장 | True | True |
| Qwen3-4B-Instruct-2507 | 추가 False Positive | 상대가 요청하지 않은 외모 평가는 불쾌감을 줄 수 있어요. 현재 논의할 내용에만 집중해 주세요. | 잘된 문장 | 잘못된 문장 | False | False |

전체 원문·모델 피드백·정답 피드백은 `representative_examples.csv`에 저장했습니다.

## 비교 분석

- **판정 성능:** Qwen이 Accuracy 86.5%, 잘못된 문장 F1 71.3%로 가장 균형이 좋습니다.
- **오류를 놓치지 않는 성향:** Kanana와 HyperCLOVA의 Recall은 100%이고 Qwen은 98.8%입니다. 대신 정상 문장을 오류로 보는 비율은 HyperCLOVA 25.7%, Kanana 17.2%, Qwen 16.1%입니다.
- **설명 유사도:** 잘못된 문장만의 규칙 기반 종합 피드백 일치율은 Kanana-1.5-8B-Instruct-2505가 57.5%로 가장 높습니다.
- **실행 가능한 교정:** 엄격한 오류 누락 규칙과 구성요소 평균을 함께 보면 Qwen3-4B-Instruct-2507이 가장 안정적입니다. Kanana는 수정문 필드를 비워 오류 누락률이 100%로 계산됐습니다.
- **속도:** HyperCLOVAX-SEED-Vision-Instruct-3B가 평균 1.71초로 가장 빠릅니다.
- **과잉 피드백:** HyperCLOVA는 정상 문장의 25.7%를 오류로 판정해 세 모델 중 가장 공격적입니다.

## 결론

- 동일 실행 조건 종합 1위는 **Qwen3-4B-Instruct-2507**입니다.
- Accuracy 86.5%, 잘못된 문장 F1 71.3%, 규칙 기반 피드백 정확도 78.3%입니다.
- 정확한 오류 탐지와 실제로 사용할 수 있는 수정 피드백을 함께 고려하면 **Qwen3-4B-Instruct-2507을 1차 후보**로 권장합니다.
- 누락 방지가 최우선이고 수정문 생성은 별도 후처리할 수 있다면 Kanana, 지연시간이 최우선이라면 HyperCLOVA도 후보가 될 수 있습니다.
- 자동 피드백 지표는 문자 유사도 기반 보조 지표이므로 최종 후보는 비공개 데이터와 사람 평가로 재검증해야 합니다.
