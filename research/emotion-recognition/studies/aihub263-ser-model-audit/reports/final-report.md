# AI-Hub 263 음원+정답지 기반 감정분류 AI 성능평가 — 최종 리포트

**작성일** 2026-08-07 · **표본** `artifacts/manifests/audit-1k.jsonl` (1,000건, seed=42)
**근거 파일** `artifacts/results/` 하위 —
`metrics.json`, `metrics-3.1-pro-collected.json`, `cost-ledger.json`, `failure-cases.json`,
`openmodel-throughput.json`, `sensitivity-dpngtm.json`, `prompt-version-audit.json`

본 리포트의 모든 수치는 위 파일에서 grep 으로 대조할 수 있다. 근거 파일에 없는 값은 싣지 않았다.
`배수`·"N배" 표기만 예외로, 근거 파일의 두 값을 나눈 **파생값**이며 본문에 그렇게 표시했다.

---

## 1. 요약

원시 한국어 음성만 입력했을 때 7감정 멀티라벨 정답지를 얼마나 재현하는지 제로샷으로 감사했다.
학습·fine-tuning·threshold fitting·후보 선정은 하지 않았다. F2 임계값은 τ=0.5 로 고정했다.

세 가지가 확인됐다.

1. **Gemini 오디오 트랙은 prevalence 베이스라인을 확실히 넘는다.** `gemini-3.6-flash` 가
   Brier 0.0499 / mAP 0.6956 으로 최고이며, 베이스라인(0.0708 / 0.2123) 대비 mAP 가 3.3배다(파생: 0.6956/0.2123).
2. **공개 SER 체크포인트 5종은 Brier 에서 전부 베이스라인에 미달한다.** mAP·F2 는 넘지만
   Brier 만 나쁘다는 것은 순위는 어느 정도 맞히면서 **확신이 과도**하다는 뜻이다.
   단일라벨 accuracy 도 5종 전부 베이스라인(0.433) 미만이다.
3. **낮은 성능의 원인을 모델 역량으로 귀속할 수 없다.** 선정 5종 중 4종이 영어 전용이고
   4종이 연기 음성 학습이다. 언어·도메인 불일치와 모델 역량이 분리되지 않는다(§6).

---

## 2. 트랙을 나눠 읽어야 하는 이유

두 트랙의 출력은 **같은 양이 아니다.**

- Gemini 에는 "이 감정을 지각할 청자의 비율"을 물었다. gold `human_mean` 과 의미론이 일치한다.
- 공개 모델은 네이티브 라벨 집합에 대한 **softmax 확률**을 낸다. 항목당 합이 1이며,
  "청자 비율"이 아니라 "어느 한 클래스일 확률"이다.

Brier 는 양쪽 모두 `human_mean` 과 비교한다. 비교 자체는 유효하지만 **동등한 조건이 아니다.**
softmax 는 구조적으로 한 라벨에 질량을 몰아주므로 다중 양성 항목에서 불리하다.
따라서 아래 표를 하나의 랭킹으로 읽어서는 안 된다.

---

## 3. 주지표

n=1,000, τ=0.5. Brier 는 낮을수록, 나머지는 높을수록 좋다.
`cov` 는 API 장애 없이 실제 수집된 항목 비율이다.

### 3.1 Gemini 오디오 트랙

| 모델 | Brier↓ | macro-F2↑ | macro-mAP↑ | acc↑ | macro-F1↑ | parse_fail | cov |
|---|---|---|---|---|---|---|---|
| *prevalence 베이스라인* | *0.0708* | *0.1251* | *0.2123* | *0.433* | *0.086* | — | — |
| **gemini-3.6-flash** | **0.0499** | 0.5106 | **0.6956** | **0.581** | **0.550** | 0 | 1.00 |
| gemini-3.5-flash | 0.0531 | 0.4722 | 0.6752 | 0.561 | 0.495 | 3 | 1.00 |
| gemini-2.5-flash | 0.0586 | **0.5183** | 0.6711 | 0.559 | 0.507 | 0 | 1.00 |
| gemini-3.5-flash-lite | 0.0736 | 0.4750 | 0.5398 | 0.535 | 0.461 | 0 | 1.00 |

`gemini-3.5-flash-lite` 는 Brier 가 베이스라인보다 나쁘지만(0.0736 > 0.0708)
mAP 0.5398 로 순위 능력은 확실히 있다. 경량 모델의 과확신 패턴이다.

#### gemini-3.1-pro-preview — 별도 취급 (n=181)

이 모델은 API 일일 쿼터(`generate_requests_per_model_per_day, limit: 250`) 때문에
**181/1,000 만 수집됐다.** 1,000건 기준 지표는 819건이 prevalence 로 대체돼
82%가 베이스라인이므로 위 표에 넣지 않는다(그 값은 `metrics.json` 에 `warning` 과 함께 남아 있다).

대신 **실제 수집된 181건만으로 재채점**했다(`metrics-3.1-pro-collected.json`).
n=181 은 본 study 의 서브그룹 하한 30 을 넘는다. 베이스라인도 같은 부분표본에서 다시 계산했다.

| n=181 | Brier↓ | macro-F2↑ | macro-mAP↑ | acc↑ | macro-F1↑ |
|---|---|---|---|---|---|
| *prevalence 베이스라인 (부분표본)* | *0.0599* | *0.1336* | *0.2379* | *0.646* | *0.112* |
| gemini-3.1-pro-preview | 0.0526 | 0.4962 | 0.6978 | 0.669 | 0.559 |

부분표본 기준으로는 `gemini-3.6-flash` 와 **동급**이다(Brier 0.0526 vs 0.0499,
mAP 0.6978 vs 0.6956). 다만 표본이 다르므로 순위를 단정할 수 없다.
1,000건을 채우려면 일일 250건 쿼터 때문에 4일이 걸린다.

### 3.2 공개 SER 체크포인트 트랙

| 모델 | Brier↓ | macro-F2↑ | macro-mAP↑ | acc↑ | macro-F1↑ | 커버리지 |
|---|---|---|---|---|---|---|
| *prevalence 베이스라인* | *0.0708* | *0.1251* | *0.2123* | *0.433* | *0.086* | — |
| 3loi/SER-Odyssey-WavLM-Categorical | 0.0771 | 0.1482 | 0.3104 | 0.329 | 0.170 | 7/7 |
| Discidius/Speech-Emotion-Classification | 0.1132 | 0.1858 | 0.2985 | 0.339 | 0.155 | 7/7 |
| Dpngtm/wav2vec2-emotion-recognition | 0.1209 | 0.1841 | 0.2615 | 0.310 | 0.174 | **6/7** |
| emotion2vec/emotion2vec_plus_large | 0.1289 | 0.2265 | 0.2946 | 0.332 | 0.186 | 7/7 |
| firdhokk/…whisper-large-v3 | 0.1423 | 0.2089 | 0.2807 | 0.303 | 0.168 | 7/7 |

**5종 전부 Brier 가 베이스라인 을 넘지 못한다.** 계획서가 정한 최소 통과선
("prevalence 베이스라인 초과")을 Brier 기준으로는 전원 미달이다.
mAP 는 5종 모두 베이스라인을 넘으므로(0.26~0.31 vs 0.21) 순위 신호는 존재한다.
즉 **무엇이 더 강한 감정인지는 어느 정도 알지만, 얼마나 강한지를 모른다.**

파싱 실패는 5종 모두 0건이다. 로컬 추론이라 API 장애도 없다.

### 3.3 감정별 average precision (gemini-3.6-flash)

| 감정 | AP | 베이스라인 AP | 배수(파생) |
|---|---|---|---|
| sadness | 0.893 | 0.643 | 1.4× |
| happiness | 0.828 | 0.078 | 10.6× |
| anger | 0.786 | 0.321 | 2.4× |
| neutral | 0.686 | 0.255 | 2.7× |
| fear | 0.603 | 0.089 | 6.8× |
| surprise | 0.551 | 0.023 | 24.0× |
| disgust | 0.523 | 0.077 | 6.8× |

희소 감정(surprise, disgust, fear)에서 베이스라인 대비 배수가 가장 크다.
절대값은 sadness 가 가장 높지만 이는 prevalence 자체가 높기 때문이다(gold 20,592/43,974).

---

## 4. 서브집계 (gemini-3.6-flash)

n<30 인 슬라이스는 지표를 내지 않고 `skipped_small_subgroup` 으로 표시한다.

| 구분 | n | Brier | F2 | mAP |
|---|---|---|---|---|
| release_4 | 332 | 0.0559 | 0.5387 | 0.7432 |
| release_5 | 227 | 0.0465 | 0.3539 | 0.7133 |
| release_5_2 | 441 | 0.0472 | 0.4957 | 0.7052 |
| quality=keep | 661 | 0.0496 | 0.5219 | 0.6937 |
| quality=low_quality | 339 | 0.0505 | 0.4901 | 0.7044 |

**`low_quality` 항목에서 성능이 사실상 떨어지지 않는다**(Brier 0.0496 vs 0.0505,
mAP 0.6937 vs 0.7044). 상류 품질 판정이 감정 지각 가능성과 무관하게 매겨졌거나,
모델이 해당 열화에 견고하다는 뜻이다. 어느 쪽인지는 본 감사로 구분되지 않는다.

release 간 F2 격차(0.354~0.539)가 Brier 격차보다 크다. τ=0.5 고정 임계값이
release 별 점수 분포 차이에 민감하기 때문으로 보인다.

fold 0 기준 `excluded_same_transcript` 슬라이스는 n=32 로 하한을 겨우 넘지만
mAP 0.9940 은 32건에서 나온 값이라 해석하지 않는다.

---

## 5. 실패 케이스 분석 (4범주)

전수는 `artifacts/results/failure-cases.json`.

### 5.1 false_positive — 162건 (gemini-3.6-flash)

| item_id | 감정 | 기대 | 실제 점수 | gold 투표 |
|---|---|---|---|---|
| `5e437bde0b3f160367c20c6f` | neutral | negative | 0.90 | 0/5, single_label=sadness |
| `5e3d3a9633e9ad176cc9bdf8` | neutral | negative | 0.90 | 0/5, single_label=sadness |
| `5e38f517ee8206179943d20a` | neutral | negative | 0.85 | 0/5, single_label=sadness |

상위 3건이 모두 **동일 패턴**이다. 사람이 만장일치로 sadness 로 들은 발화를
모델이 neutral 로 강하게 판정했다. 한국어의 낮고 평탄한 슬픔 억양을 무표정으로
읽는 실패로 보인다. 이 방향의 혼동이 neutral AP(0.686)를 sadness AP(0.893)보다
낮게 만드는 주요 원인으로 추정된다.

### 5.2 false_negative — 567건 (gemini-3.6-flash)

| item_id | 감정 | 기대 | 실제 점수 | gold 투표 |
|---|---|---|---|---|
| `5e397c07dbc4b7182a6aa7b3` | disgust | positive | **0.00** | **5/5** |
| `5f850a029e04b149046cc8dd` | fear | positive | **0.00** | **5/5** |
| `5e4689c7c38c123b9ec6d6d6` | disgust | positive | **0.00** | **5/5** |

false_negative 가 false_positive 의 3.5배다(파생: 567/162). 모델이 전반적으로 **보수적**이다.
특히 만장일치 disgust/fear 에 0.00 을 주는 사례가 있다 — 부분적 과소평가가 아니라
해당 감정 자체를 지각하지 못한 것이다. F2(β=2, recall 가중)를 주지표로 택한 것이
이 비대칭을 드러냈다.

### 5.3 label_space_mismatch — 239건 (Dpngtm)

| item_id | 감정 | 기대 | 실제 | 사유 |
|---|---|---|---|---|
| `5f708754f8fac448cc0a61ba` | neutral | positive | 0.00 (고정) | 모델 라벨 공간에 `neutral` 없음 |
| `5e36705f7995ef170fc0e8e7` | neutral | positive | 0.00 (고정) | 동일 |
| `5f78123c111dfd48d40fd59d` | neutral | positive | 0.00 (고정) | 동일 |

`Dpngtm/wav2vec2-emotion-recognition` 은 RAVDESS 라벨 체계라 `neutral` 이 없고 `calm` 만 있다.
표본의 neutral 양성 239건 전부가 구조적으로 0점이다. **모델 역량이 아니라 라벨 공간 문제다.**

**민감도 분석** (`sensitivity-dpngtm.json`) — `calm → neutral` 로 흡수하면:

| 매핑 | Brier↓ | F2↑ | mAP↑ | acc↑ | neutral AP |
|---|---|---|---|---|---|
| 주 매핑 (`calm`=unmapped) | 0.1209 | 0.1841 | 0.2615 | 0.310 | 0.255 |
| 변형 (`calm`→`neutral`) | 0.1235 | 0.1948 | 0.2718 | 0.289 | 0.327 |

neutral AP 는 0.255→0.327 로 오르지만 Brier 는 오히려 나빠지고 accuracy 는 떨어진다.
`calm` 이 `neutral` 의 대체물로 충분하지 않다는 뜻이며, 주 매핑에서 흡수하지 않은 결정을 지지한다.

### 5.4 parse_failure — 3건 (gemini-3.5-flash), 나머지 모델 0건

| item_id | finishReason | 출력 토큰 |
|---|---|---|
| `5f66126b9e04b149046cb628` | MAX_TOKENS | 3,648 |
| `5fbcc326576e9378b67ad048` | MAX_TOKENS | 3,633 |
| `5f924d619e04b149046cdc61` | MAX_TOKENS | 3,725 |

`gemini-3.5-flash` 가 소수 값에 `0.000…0` 을 수천 자리 출력하는 **퇴화 디코딩**에 빠진 사례다.
`maxOutputTokens=4096` 상한에서 잘렸다. 상한이 없던 초기 실행에서는 한 건이
**65,909 토큰**까지 갔다(§7). 이 3건은 모델 고유 거동이므로 지표에 남겨 계상했다.

공개 모델 5종은 parse_failure 0건이다.

---

## 6. 한계 — 반드시 함께 읽어야 할 사항

### 6.1 Claude / Codex 트랙을 오디오 미지원으로 대체했다

원 요청은 "Claude Code 최신 4개 모델 + Codex GPT-5.6 sol/terra/luna" 였다.
**Claude 모델군은 오디오 입력을 지원하지 않는다**(image/PDF/document/text 만).
Codex 계열도 CLI 에이전트로 WAV 를 감정분류 입력으로 넣는 경로가 없다.

ASR→텍스트 우회는 "음원과 정답지만으로 판단한다"는 조건을 깨므로 **채택하지 않았다.**
사용자 결정에 따라 오디오 입력을 지원하는 Gemini 계열로 대체했다.
따라서 본 리포트는 원 요청의 모델 목록에 대한 평가가 아니다.

대조군으로 계획했던 `gemini-2.5-pro` 는 이 API 키에서 HTTP 404
("no longer available to new users")라 `gemini-2.5-flash` 로 대체했다.

### 6.2 공개 모델 5종 중 4종이 영어 전용이다

선정 기준 (a)"한국어 또는 다국어 지원"과 (c)"최근 12개월 내 갱신"을 **동시에** 만족하는
공개 SER 체크포인트는 존재하지 않았다(HF 205개 후보 조사, `protocol/candidate-survey.md`).
사용자 승인 하에 두 기준을 완화했다.

결과적으로 **낮은 성능이 모델 역량 부족인지 언어 불일치인지 구분되지 않는다.**
유일한 다국어 모델 `emotion2vec_plus_large` 도 Brier 0.1289 로 예외가 아니었으므로,
언어 불일치만으로 전부 설명되지는 않는다. 다만 이 관측 하나로 교란을 배제할 수는 없다.

추가로 4종이 RAVDESS/CREMA-D 등 **연기 음성** 학습이다. AI-Hub 263 은 자연 발화라
도메인 격차가 겹쳐 있다.

### 6.3 프롬프트 버전이 모델별로 혼재한다

실행 중 퇴화 디코딩을 막기 위해 프롬프트에 "소수점 두 자리" 문구를 추가했다.
그 결과 수집 시점에 따라 프롬프트 버전이 갈렸다.

`artifacts/results/prompt-version-audit.json` (파일 mtime 대 커밋 `82916cb` 시각으로 판별):

| 모델 | 구버전 | 신버전 |
|---|---|---|
| gemini-3.6-flash | 1,000 | 0 |
| gemini-3.5-flash | 687 | 313 |
| gemini-3.5-flash-lite | 12 | 988 |
| gemini-2.5-flash | 0 | 1,000 |
| gemini-3.1-pro-preview | 0 | 1,000 |
| **합계** | **1,699** | **3,301** |

(`gemini-3.1-pro-preview` 의 1,000 은 실패 기록을 포함한 파일 수다. 성공 수집은 181건이다.)

추가된 문구는 **출력 숫자 형식만 제약**하고 과제·라벨 집합·점수 의미론은 바꾸지 않는다.
통일하려면 약 3,300건 재실행이 필요해 토큰 절약 요청에 따라 생략했다.
이후 기록에는 `prompt_sha` 를 남긴다. `gemini-3.6-flash` 와 `gemini-2.5-flash` 는
각각 단일 버전이므로 두 모델 간 비교는 이 교란의 영향을 받는다.

### 6.4 τ=0.5 고정

제로샷 감사이므로 모델별 최적 임계값을 탐색하지 않았다(탐색은 fitting 에 해당).
F2 수치는 임계값 선택에 민감하며, 각 모델의 점수 분포가 다르므로
**F2 랭킹은 mAP 랭킹보다 신뢰도가 낮다.** mAP 는 임계값과 무관하다.

### 6.5 fold freeze

`aihub263-folds.json` 은 leave-one-release-out 3-fold 이며 3개 fold `test_ids` 의
합집합이 전체 43,974 다. "frozen test 제외"는 구현 불가라 각 항목에 fold 소속을 기록하는
방식으로 대체했다. 본 감사는 학습·threshold fitting·candidate selection 을 하지 않으므로
`multilabel-speech-emotion-scoring` study 의 freeze 를 소비하지 않는다.
**본 감사 결과를 해당 study 의 후보 재선정에 사용하지 않는다.**

---

## 7. 비용·처리량 실측

### 7.1 Gemini 토큰 (`cost-ledger.json`)

단가는 계약별로 달라 금액 환산은 하지 않는다.

| 모델 | 성공 수집 | 총 토큰 | prompt | output | thoughts |
|---|---|---|---|---|---|
| gemini-2.5-flash | 1,000 | 1,054,314 | 356,789 | 55,321 | 642,204 |
| gemini-3.5-flash | 997 | 833,189 | 292,848 | 147,286 | 393,055 |
| gemini-3.6-flash | 1,000 | 640,644 | 283,052 | 58,121 | 299,471 |
| gemini-3.5-flash-lite | 1,000 | 384,835 | 313,742 | 71,093 | 0 |
| gemini-3.1-pro-preview | 181 (부분) | 125,620 | 54,141 | 13,628 | 57,851 |
| **합계** | **4,178** | **3,038,602** | | | |

호출 파일 수는 5,000 건이며 그 중 성공 수집이 4,178 건이다. 차이 822 건은
`gemini-3.1-pro-preview` 의 쿼터 실패 819 건(토큰 소모 거의 없음)과 `gemini-3.5-flash` 의
파싱 실패 3 건이다.

`gemini-3.5-flash` 의 output 토큰이 다른 모델의 2~3배인 것은 §5.4 의 퇴화 디코딩 때문이다.
`gemini-3.5-flash-lite` 는 thinking 토큰이 0 이라 건당 비용이 가장 낮다(385 토큰/건).

**이 표는 최종 상태의 사용량이며, 실행 중 폐기된 시도는 포함하지 않는다.**
실제 과금 물량은 이보다 크다(`cost-ledger.json` 의 `discarded_attempts`).
1차 중단 시점 집계가 **2,145,498 토큰**, 2차 집계가 **3,774,596 토큰**이었다.
폐기된 기록은 HTTP 429 1,058건과 `maxOutputTokens=512` 설정 오류 975건이며,
purge 가 해당 응답 파일을 지웠으므로 정확한 재구성은 불가능하다.
단일 호출 최대 관측치는 **65,909 토큰**이었다(퇴화 디코딩, `gemini-3.5-flash`).
초기 실행에서 `maxOutputTokens` 상한이 없어 퇴화 디코딩이 한 건에 65,909 토큰까지
소비했고, 이 때문에 API 선불 크레딧이 소진돼 1,058건이 HTTP 429 로 실패했다.
이후 상한을 512 로 두자 thinking 토큰(~490)이 예산을 먹어 정답에 6~8 토큰만 남는
2차 장애가 발생해 975건이 추가로 죽었다. 최종적으로 4096 으로 확정했다.
`thinkingBudget=0` 이 토큰상 가장 저렴했으나 `gemini-3.6-flash` 와
`gemini-3.5-flash-lite` 가 HTTP 400 으로 거부해 공통 조건이 될 수 없었다.

### 7.2 공개 모델 처리량 (`openmodel-throughput.json`)

| 모델 | device | 초/건 | 1,000건 소요 | 라벨 커버리지 |
|---|---|---|---|---|
| Dpngtm/wav2vec2-emotion-recognition | mps | 0.094 | 95초 | 6/7 |
| Discidius/Speech-Emotion-Classification | mps | 0.102 | 102초 | 7/7 |
| 3loi/SER-Odyssey-WavLM-Categorical | mps | 0.646 | 647초 | 7/7 |
| emotion2vec/emotion2vec_plus_large | cpu | 0.696 | 697초 | 7/7 |
| firdhokk/…whisper-large-v3 | mps | 1.837 | 1,852초 | 7/7 |

`emotion2vec` 은 funasr 로더가 MPS 를 지원하지 않아 CPU 로 실행했다.
로컬 추론은 API 호출 대비 2~3 자릿수 빠르며 비용이 0 이다.

---

## 8. 재현

```bash
cd research/emotion-recognition/studies/aihub263-ser-model-audit
uv sync --group dev --group openmodel

uv run python -m k_manner_ser_audit.build_manifest          # 표본 (결정적, 바이트 동일)
uv run python -m k_manner_ser_audit.run_gemini_track --concurrency 6
uv run python -m k_manner_ser_audit.run_openmodel_track
uv run python -m k_manner_ser_audit.score --subgroups

uv run pytest -q            # 52건
uv run pytest -q -m network # HF/Gemini 실측 대조 2건
```

`gemini-3.1-pro-preview` 를 1,000건까지 채우려면 일일 250건 쿼터 때문에 4일이 걸린다.

---

## 9. 후속 제안

1. **`gemini-3.6-flash` 를 실용 후보로 검토할 가치가 있다.** 다만 본 감사는 threshold fitting 을
   하지 않았으므로, 실사용 전에 별도 validation split 에서 감정별 임계값을 정해야 한다.
   그 작업은 freeze 를 소비하므로 본 study 밖에서 수행해야 한다.
2. **공개 모델의 확신 과잉은 보정(calibration)으로 개선될 수 있다.** mAP 가 베이스라인을 넘는데
   Brier 가 미달이라는 패턴은 순위는 살아 있고 스케일만 틀렸다는 신호다.
   temperature scaling 등을 검증할 가치가 있으나 이는 fitting 이므로 별도 study 가 필요하다.
3. **한국어 SER 공개 체크포인트의 부재가 확인됐다.** 조사 205개 중 한국어 전용은 2022년 2종뿐이며
   disgust 를 표현하지 못한다. 이 공백 자체가 `multilabel-speech-emotion-scoring` study 의
   자체 학습 근거를 강화한다.
4. **neutral↔sadness 혼동**(§5.1)이 최상위 실패 패턴이다. 한국어 슬픔 억양의 음향 특징을
   별도로 분석할 가치가 있다.
