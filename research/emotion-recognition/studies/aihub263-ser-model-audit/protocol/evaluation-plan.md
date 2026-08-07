# 평가 계획 — AI-Hub 263 감정분류 모델 제로샷 감사

## 원칙

본 감사는 **학습·threshold fitting·candidate selection 을 일절 하지 않는 제로샷 감사**다.
따라서 `multilabel-speech-emotion-scoring` study 의 frozen test 원칙을 소비하지 않는다.
**본 감사 결과를 해당 study 의 후보 재선정에 사용하지 않는다.**

`aihub263-gold.jsonl` / `aihub263-folds.json` 은 읽기 전용이다.
`tests/test_manifest.py::test_source_manifests_untouched` 가 두 파일의 sha256 을 고정한다.

fold 는 leave-one-release-out 이라 3개 fold 의 `test_ids` 합집합이 전체 43,974다.
"frozen test 항목 제외"는 구현 불가이므로, 대신 표본 각 항목에 fold 별 소속을 기록해
사후에 어떤 fold 기준으로도 서브집계할 수 있게 한다.

## 표본

`artifacts/manifests/audit-1k.jsonl` — 1,000개. 추출 알고리즘은 `sampling-plan.md`.

## 주지표

모두 7감정에 대한 macro 평균이다.

| 지표 | 정의 | mask |
|---|---|---|
| class-macro Brier | 감정별 `mean((score - human_mean)^2)` 의 macro 평균 | mask 없음 — 모든 유효 soft target 사용 |
| macro-F2 | 감정별 F2(β=2, recall 가중) 의 macro 평균 | `hard_mask == false` 셀 제외 |
| macro-mAP | 감정별 average precision 의 macro 평균 | `hard_mask == false` 셀 제외 |

`hard_mask == false` 는 `hard_gold == "ambiguous"`(정확히 1표)와 동치다.
`hard_positive`(= `hard_gold == "positive"`)를 이진 정답으로 쓴다.

F2 는 임계값이 필요하다. **본 감사는 threshold fitting 을 하지 않으므로 τ=0.5 로 고정**한다.
모델별 최적 임계값 탐색은 fitting 에 해당하므로 수행하지 않는다. 이 결정은 리포트에 명시한다.

## 부지표

`vote_counts` 최빈값 파생 단일라벨 7-class 에 대한 accuracy, macro-F1.
모델 예측의 argmax 를 예측 라벨로 쓴다. `single_label_tied == true` 항목은
전체 집계에 포함하되 서브집계로 따로 보고한다.

## 베이스라인

- **prevalence 베이스라인**: 모든 항목에 대해 감정별 표본 prevalence 를 상수 점수로 예측.
  Brier 는 이 값이 최소 통과선이다.
- 참조: `multilabel-speech-emotion-scoring` 의 `validation-baselines.json` 수치를 비교 참고로 인용하되,
  표본이 다르므로 직접 비교하지 않는다.

절대 목표치는 사전 설정하지 않는다(탐색적 감사). 최소 통과선은 "prevalence 베이스라인 초과"다.

## parse_failure

응답 파싱 실패·refusal·타임아웃은 `parse_failure` 로 별도 카운트한다.
지표 산출에서 **제외하지 않는다** — 성능의 일부다. 해당 항목의 점수 벡터는
prevalence 베이스라인 값으로 대체(impute)하고, 대체 건수를 리포트에 명시한다.

## 서브집계

`release`(3) × `quality_decision`(keep / low_quality / review) × `fold_membership`(fold 별 4값).

## 실패 케이스 분류

`false_positive` / `false_negative` / `label_space_mismatch` / `parse_failure` 4범주.
각 범주 최소 3건을 `item_id`·기대·실제와 함께 정성 분석한다.

## Brier 픽스처의 상한 (T6 AC 해석)

soft target 이 `human_mean`(예: 0.6)이면 "완전오답"의 Brier 는 1이 아니라 0.36 이다.
따라서 `tests/test_scoring.py` 의 Brier=0 / Brier=1 픽스처는
`human_mean` 이 정확히 0 또는 1인 합성 항목으로 구성한다. 실데이터에는 이 제약을 적용하지 않는다.

## 전송 정책 (T4/T5 공통)

모델 입력에는 **원시 WAV 와 7감정 라벨 집합만** 넣는다.
전사(`normalized_source_text`), 파일명, `item_id`, `wav_path`, 정답(`hard_gold`/`hard_positive`/
`hard_mask`/`vote_counts`/`human_mean`/`single_label`), `release`, 화자 속성은 전송하지 않는다.
`tests/test_payload.py` 가 두 트랙의 요청 payload 에 대해 이를 assert 한다.
