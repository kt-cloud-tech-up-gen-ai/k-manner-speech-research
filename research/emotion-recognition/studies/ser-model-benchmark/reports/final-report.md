# 한국어 억양·감정 모델 벤치마크 결과

- 평가일: 2026-07-23
- 추가 hosted 모델 평가일: 2026-07-24
- 정확도·개선 연구 실행 구간: 15:38–16:44 KST, 66분 이상
- 주 평가: Hi,KIA 중복 제거 487개, 8화자 leave-one-speaker-out
- 주 지표: macro-F1, 보조 지표: accuracy, weighted-F1, balanced accuracy
- 판정 원칙: 서로 다른 데이터셋과 입력 트랙의 점수를 합치지 않는다.

## 1. 결론

2026-07-24 확대 평가를 반영하면 Hi,KIA 공통 음향표현 트랙 hosted model의
최고 점추정은 `Claude Haiku 4.5 / low + 음향 prototype`이다.

- accuracy 0.6838
- macro-F1 0.6723
- weighted-F1 0.6774
- balanced accuracy 0.6767
- invalid 0/487

`Claude Opus 4.8 / high + 음향 prototype`은 accuracy 0.6735,
macro-F1 0.6682로 Haiku와 실질적으로 동률이다. paired speaker bootstrap의
Haiku-Opus macro-F1 차이는 +0.0041, 95% CI `[-0.0365, 0.0461]`이므로
한 모델이 더 정확하다고 결론내릴 수 없다. 기존 Fable과 Sol 대비 Haiku의
점추정도 높았지만 각각의 paired 95% CI가 0을 포함했다.

비용까지 포함한 권고는 다르다.

1. 운영 기본안: 음향 특징 class-weighted logistic regression
   (accuracy 0.6776, macro-F1 0.6725)
2. hosted fallback 또는 설명 가능한 재판정: GPT-5.6 Sol / medium + prototype
3. hosted 품질 점추정 최우선: Claude Haiku 4.5 / low + prototype
4. hosted 품질과 latency 절충: Claude Fable 5 / low + prototype

로컬 선형 기준선은 Haiku와 macro-F1이 사실상 같고 추론은 훨씬 빠르다. 따라서
hosted LLM을 모든 발화에 호출하기보다, 선형 모델의 낮은 신뢰도 표본만 LLM에
보내는 cascade가 가장 가성비 있는 다음 단계다.

## 2. 데이터 적합성 감사

| 데이터셋 | 실제 감사 결과 | 정식 평가 적합성 |
|---|---|---|
| Hi,KIA | WAV 488개, 8화자, 4감정, 5.22분, 48 kHz stereo. 사람 다수결과 의도 라벨 일치 67.62%, Fleiss κ 약 0.462. 완전 중복 1쌍 | 중복 1개 제거 및 공식 8화자 홀드아웃 조건으로 주 평가에 사용 가능. 고정 기동어·소규모이므로 일반 한국어 감정 인식으로 확대 해석 불가 |
| AI-Hub 286 | 오디오/전사 22,087쌍, 7감정, 37.40시간, 전문 여성 성우 1명, 정규화 전사 6,665종 | 단일 화자 통제 평가에만 사용 가능. 전사 그룹 분리가 필수이며 화자 일반화 평가는 불가 |
| AI-Hub 71631 | 메타데이터 27,533발화·90대화·46화자. 현재 추출 오디오는 6개뿐이고 segment overlap/end-point 문제가 있음 | 현재 상태로 정식 평가 불가. 전체 압축 해제, 세그멘테이션 수정, 대화 component 단위 분리 후 재검토 |
| Daje Korean TTS | 전체 합성 120개 중 감정·억양 대상 50개. subtype당 표본 1개, 라이선스 표기 충돌 | smoke/challenge 전용. 정확도 순위에서 제외 |

Hi,KIA의 public 입력에는 opaque ID, 고정 음향 특징, 화자 내 z-score만 포함했다.
파일명, 화자, 정답, 경로는 private gold에만 두었다. 입력 item-set SHA-256은
`7b4ea6af2ac1568c682e8693177f788c68b7d545bc5a69c88fb3f62bcff3e1ba`다.

## 3. 평가 설계

### 공통 표현 트랙

Claude Code와 Codex에는 같은 13개 음향 요약과 화자 내 z-score를 JSON으로 주었다.
전사는 고정 기동어라 제외했다. 모든 invalid, timeout, illegal label은 오답 처리했다.

### 원시 음성 트랙

Hugging Face 모델만 WAV를 직접 사용했다. Claude Code/Codex CLI의 이번 인터페이스에는
동등한 audio attachment 경로가 없으므로 HF raw-audio 결과와 hosted 공통표현 결과를
동일 조건의 단일 순위로 해석하지 않는다.

### 분할·통계

- Hi,KIA: 완전 중복 1개 제거 후 공식 8-fold leave-one-speaker-out
- 신뢰구간: 화자 cluster bootstrap
- 모델 차이: paired speaker cluster bootstrap 10,000회
- 실질 차이 기준: macro-F1 0.02
- 개발 패널: 16개 contract smoke 후 64개 화자×감정 균형 panel
- final에는 개발에서 남은 공급자별 상위 후보만 진입

## 4. 후보 스크리닝

16개 smoke에서 아래 18개 조합을 병렬 평가했다.

- Claude Code: Fable, Sonnet, Opus × low, medium, high
- Codex: GPT-5.6 Sol, Terra, Luna × low, medium, high

`xhigh`/`max`는 high가 포화되지 않을 때만 추가하기로 했으나, high가 일관된 개선을
보이지 않아 실행하지 않았다. 16개 smoke의 최고 accuracy는 Sol medium, Sol high,
Fable low, Luna low가 모두 0.5625였다. 64개 baseline 개발 패널은 다음과 같았다.

| 후보 | accuracy | macro-F1 | batch 평균 |
|---|---:|---:|---:|
| Codex Sol / medium | 0.4688 | 0.4591 | 20.21초 |
| Claude Fable / low | 0.4375 | 0.4223 | 18.61초 |
| Claude Sonnet / low | 0.4375 | 0.4180 | 20.78초 |
| Codex Luna / low | 0.3906 | 0.3753 | 13.20초 |

effort를 높인다고 정확도가 단조 증가하지 않았다. 이 구조화 4분류에서는 가장 낮은
충분 effort를 쓰는 것이 더 효율적이었다.

## 5. 잠긴 정식 결과

### Hi,KIA 공통 표현, 487개

| 후보 | accuracy | macro-F1 | weighted-F1 | balanced acc. | macro-F1 95% CI | invalid |
|---|---:|---:|---:|---:|---:|---:|
| Acoustic logistic regression | **0.6776** | **0.6725** | **0.6796** | **0.6726** | [0.6130, 0.7202] | 0 |
| Claude Fable / low + prototype | 0.6550 | 0.6488 | 0.6542 | 0.6523 | [0.6024, 0.7070] | 0 |
| Codex Sol / medium + prototype | 0.6489 | 0.6447 | 0.6509 | 0.6456 | [0.5734, 0.7139] | 0 |
| HF Korean Wav2Vec2 embedding + acoustic fusion | 0.6099 | 0.6080 | — | — | — | 0 |
| Claude Fable / low baseline prompt | 0.6037 | 0.5966 | 0.6016 | 0.6014 | [0.5222, 0.6742] | 0 |
| Codex Sol / medium baseline prompt | 0.5565 | 0.5499 | 0.5560 | 0.5518 | [0.4800, 0.6470] | 0 |
| HF Korean Wav2Vec2 frozen embedding | 0.4990 | 0.4973 | — | — | — | 0 |

HF encoder는 `Kkonjeong/wav2vec2-base-korean` revision
`fa03d1a7138f1900131393cc7cb74f77926f177a`를 고정하고, frozen mean hidden
embedding 위에 동일한 LOSO class-weighted logistic head를 seed 5개로 학습했다.
음향 특징을 결합하자 macro-F1이 +0.1107 개선됐지만 순수 음향 기준선에는 못 미쳤다.

### 클래스별 F1

| 후보 | angry | happy | neutral | sad |
|---|---:|---:|---:|---:|
| Fable + prototype | 0.5902 | 0.6041 | 0.5860 | 0.8148 |
| Sol + prototype | 0.5643 | 0.6235 | 0.5893 | 0.8015 |

두 후보 모두 `sad`가 쉽고 `angry`가 가장 약했다. 487개 중 418개(85.8%)에서 같은
예측을 했지만, 한쪽이라도 맞으면 맞다고 보는 oracle accuracy는 0.7105였다.
따라서 무조건 두 모델을 호출하는 다수결보다는 두 모델이 불일치하거나 로컬 모델의
신뢰도가 낮을 때만 별도 arbiter를 호출하는 방식에 개선 여지가 있다.

## 6. 가성비 개선 실험

개선은 held-out 화자의 라벨을 보지 않고, 나머지 7화자의 감정별 13개
speaker-relative feature 중앙값을 compact prototype으로 프롬프트에 추가한 것이다.

| 후보 | baseline macro-F1 | 개선 macro-F1 | Δ | paired 95% CI |
|---|---:|---:|---:|---:|
| Claude Fable / low | 0.5966 | 0.6488 | +0.0522 | [-0.0033, 0.1205] |
| Codex Sol / medium | 0.5499 | 0.6447 | **+0.0947** | **[0.0416, 0.1512]** |

Sol의 개선은 화자 cluster 기준으로도 양수였다. Fable은 점추정상 개선됐지만 화자 수가
8명뿐이라 구간이 0을 조금 포함한다. 추가로 시도할 가치가 높은 순서는 다음과 같다.

1. logistic confidence가 낮은 표본만 Sol에 보내는 cascade
2. angry/happy 전용 보정 head 또는 pairwise second stage
3. CADKES/대규모 자연 대화 데이터 확보 후 speaker-disjoint calibration
4. 확률 calibration과 abstention threshold를 개발셋에서 고정
5. 더 높은 effort가 아니라 짧은 prototype과 batch 크기 최적화

## 7. 비용과 응답 속도

LOSO final은 화자당 한 batch로 호출했다. 따라서 `effective/item`은 처리량 관점의
batch wall time / item 수이며 단일 발화 요청 지연과 같지 않다.

| 후보 | batch 평균 | effective/item 평균 | 단일 요청 평균 (n=3) | 단일 요청 p95 | 비용 |
|---|---:|---:|---:|---:|---:|
| Fable + prototype | 70.39초 (p95 80.53) | 1.156초 (p95 1.314) | **5.725초** | **7.243초** | CLI 보고 $6.9186 / 487; 단건 평균 $0.0551 |
| Sol + prototype | 84.03초 (p95 129.64) | 1.380초 (p95 2.111) | 6.191초 | 8.134초 | 구독 내 한계비용 $0; API 상당 약 $2.4171 / 487 |
| HF embedding/fusion | — | warm 0.0757초 | — | warm 0.0821초 | 로컬 CPU 비용, 금액 미산정 |
| Acoustic logistic 전체 파이프라인 | — | 0.00543초 | — | — | 로컬 CPU 비용, 금액 미산정 |

Sol API 상당 비용은 관측 token에 당시 공식 가격을 적용했다. 총 input에서 cached input을
빼고 `$5/MTok`, cached input `$0.50/MTok`, output `$30/MTok`을 적용했으며
`output_tokens`가 reasoning을 포함한다고 가정해 reasoning을 중복 과금하지 않았다.
Fable은 Claude Code가 직접 보고한 비용을 사용했다.

단일 요청은 같은 optimized 입력의 앞 3개 표본을 concurrency 1로 순차 측정했다.
표본이 작으므로 Fable이 0.47초 빠르다는 차이는 승자 판정에 사용하지 않는다.
Sol 단건은 CLI system/context 때문에 약 20k input token/회가 관측되어 API 상당 비용이
평균 약 $0.1023/건이었다. 반대로 batch에서는 고정비가 분산되어 약 $0.0050/건이다.
Fable도 단건 평균 $0.0551 대비 batch 약 $0.0142/건이었다. 두 모델 모두 latency와
비용을 위해 batch 또는 cascade가 필요하다.

로컬 acoustic 전체 파이프라인은 fresh process로 487개 특징 추출을 3회 측정해
2.966/2.421/2.552초, 평균 0.00543초/item이었다. logistic head 자체 평균
0.000006초를 합쳐도 hosted 호출보다 세 자릿수 이상 빠르다.

### 7.1 로컬 추론 컴퓨터 사양

로컬 모델의 실측 환경은 Apple M1 Pro 8-core CPU, 32 GB unified memory를 탑재한
MacBook Pro였으며 모든 결과는 GPU를 사용하지 않은 CPU 추론이다. 아래 최소·권장
사양은 짧은 단건 음성, batch size 1을 기준으로 모델 가중치와 실행 오버헤드에서
산정한 운영 추정치다. 별도 하드웨어별 벤치마크 결과가 아니므로 처리량 보장은 아니다.

| 모델 | 활성 파라미터 | 최소 사양 | 권장 사양 | GPU | 모델 저장공간 | M1 Pro CPU 실측 |
|---|---:|---|---|---|---:|---:|
| Acoustic logistic regression | 108 | 2-core CPU, RAM 2 GB | 4-core CPU, RAM 4 GB | 불필요 | 1 MB 미만 | 전체 파이프라인 5.43 ms/item; head 0.006 ms/item |
| Korean Wav2Vec2 frozen embedding + logistic head | 94,374,788 | 현대적 4-core CPU, RAM 8 GB | 8-core CPU, RAM 16 GB | 선택; 사용 시 VRAM 4 GB 이상 | 약 378 MB | warm 평균 75.7 ms/item, p95 82.1 ms |
| Korean Wav2Vec2 embedding + acoustic fusion | 94,374,892 | 현대적 4-core CPU, RAM 8 GB | 8-core CPU, RAM 16 GB | 선택; 사용 시 VRAM 4 GB 이상 | 약 378 MB | encoder 75.7 ms/item; 전체는 acoustic 추출 포함 약 76–81 ms/item 추정 |
| Jungjongho XLSR Korean SER | 316,493,445 | 4-core CPU, RAM 8 GB | 8-core CPU, RAM 16 GB | 실시간·동시 처리 시 VRAM 6 GB 이상 권장 | 약 1.27 GB | 평균 2.355 s/item, p95 4.858 s |

Acoustic logistic regression의 모델 파일 자체는 매우 작고 실제 설치 용량은
Python, NumPy, scikit-learn, Praat-Parselmouth 환경이 지배한다. Wav2Vec2 계열의
FP32 가중치 메모리는 base/fusion 약 360 MiB, XLSR 약 1.18 GiB지만, PyTorch와
중간 activation을 고려해 표의 RAM 여유를 권장한다. 음성이 길거나 batch를 키우면
특히 Transformer attention의 메모리와 지연이 증가한다.

Fusion 결과는 저장된 embedding을 재사용했으므로 75.7 ms는 encoder 구간 실측이다.
온라인 전체 파이프라인의 76–81 ms는 acoustic 파이프라인 5.43 ms를 더한 근사이며
별도 종단 측정값은 아니다. Wav2Vec2 base의 최초 `cold_load_sec=413.322`에는
체크포인트 다운로드가 포함되어 정상적인 재시작 로딩 시간으로 해석하지 않는다.

Claude Fable과 Codex Sol을 포함한 hosted 후보는 로컬 CLI에서 요청했지만 모델
추론은 공급자 서버에서 수행됐으므로 로컬 모델 사양 표에서 제외한다.

### 7.2 추가 hosted 모델 평가 (2026-07-24)

초기 final에 포함되지 않았던 Terra, Luna, Opus 4.8, Sonnet 5, Haiku 4.5를
동일한 Hi,KIA 487개 LOSO prototype 조건으로 추가 평가했다. 기존 smoke에서 가장
나았던 effort를 사용해 Terra는 medium, Luna는 low, Opus는 high, Sonnet은 low로
고정했다. 기존 후보표에 없던 Haiku는 low로 실행했다.

| 후보 | accuracy | macro-F1 | weighted-F1 | balanced acc. | macro-F1 95% CI | invalid |
|---|---:|---:|---:|---:|---:|---:|
| Claude Haiku 4.5 / low | **0.6838** | **0.6723** | **0.6774** | **0.6767** | [0.6073, 0.7441] | 0 |
| Claude Opus 4.8 / high | 0.6735 | 0.6682 | 0.6741 | 0.6677 | [0.6166, 0.7266] | 0 |
| Codex Terra / medium | 0.6324 | 0.6261 | 0.6328 | 0.6268 | [0.5588, 0.6912] | 0 |
| Claude Sonnet 5 / low | 0.6304 | 0.6211 | 0.6303 | 0.6227 | [0.5665, 0.6863] | 0 |
| Codex Luna / low | 0.5770 | 0.5631 | 0.5694 | 0.5726 | [0.4960, 0.6337] | 0 |

Haiku는 hosted 후보 중 최고 점추정이지만 단독 우승으로 볼 수 없다. paired speaker
bootstrap에서 Haiku-Opus macro-F1 차이는 +0.0041, 95% CI
`[-0.0365, 0.0461]`이었다. Haiku-Fable은 +0.0235
`[-0.0351, 0.0834]`, Haiku-Sol은 +0.0276 `[-0.0172, 0.0746]`로 모두
0을 포함했다. Haiku의 macro-F1 0.6723은 로컬 logistic regression 0.6725와
점추정상 사실상 같지만, logistic regression은 평균 5.43 ms/item으로 훨씬 빠르다.

단건 응답속도는 기존과 같은 optimized 입력 앞 3개를 batch size 1,
concurrency 1로 순차 측정했다.

| 후보 | 3회 실측 (초) | 평균 | p50 | p95 | 성공 |
|---|---|---:|---:|---:|---:|
| Codex Luna / low | 7.647 / 6.022 / 6.033 | **6.567** | 6.033 | 7.486 | 3/3 |
| Codex Terra / medium | 6.504 / 5.441 / 8.487 | 6.811 | 6.504 | 8.289 | 3/3 |
| Claude Sonnet 5 / low | 11.836 / 6.263 / 4.732 | 7.610 | 6.263 | 11.279 | 3/3 |
| Claude Opus 4.8 / high | 15.623 / 11.329 / 30.839 | 19.264 | 15.623 | 29.317 | 3/3 |
| Claude Haiku 4.5 / low | 171.648 / 32.158 / 91.077 | 98.294 | 91.077 | 163.591 | 3/3 |

`n=3`이므로 미세한 속도 순위를 확정할 수는 없지만, 이번 측정에서 Haiku의 tail은
다른 후보보다 명백히 컸다. Haiku는 품질 점추정이 가장 높았으나 단건 latency가
매우 불안정해 품질-지연 Pareto 우위는 아니다.

정확도 병렬 run에서 Opus/high는 8개 fold 중 4개가 두 차례 600초 timeout됐다.
실패 artifact를 보존한 뒤 동시성 1로 M1/M3/M4를
525.18/554.67/693.97초에 회복했다. F8 단일 70개 재실행은 788.53초 뒤 ID
2개를 누락해 invalid였고, 35개씩 두 batch(530.14/378.78초)로 다시 실행해 최종
invalid를 0으로 만들었다. 따라서 Opus의 최종 F1은 유효하지만 batch latency는
다른 후보와 동일 조건 비교가 아니며, 큰 batch의 timeout·누락 위험이 확인됐다.

Claude Code telemetry에는 요청 모델 외 보조 canonical model이 함께 기록됐다.
Haiku와 Opus 실행에는 `claude-haiku-4-5`와 `claude-opus-4-8`, Sonnet 실행에는
여기에 `claude-sonnet-5`도 관측됐다. 따라서 이 결과는 순수 API 모델 단독 성능이
아니라 Claude Code CLI system prompt와 내부 보조 모델을 포함한 시스템 벤치마크다.

## 8. 보조 HF emotion checkpoint 진단

`jungjongho/wav2vec2-xlsr-korean-speech-emotion-recognition`은 config가
Transformers 4.22 시절 사용자 정의 `Wav2Vec2ForSpeechClassification`을 가리킨다.
현재 `AutoModelForAudioClassification`로 그대로 열면 저장된
`classifier.dense/out_proj`가 로드되지 않고 새 `projector/classifier`가 무작위
초기화된다. 이 잘못된 경로의 결과는 폐기했다.

저장된 legacy head를 명시적으로 로드한 뒤, 라벨이 호환되는 AI-Hub 286의
5감정 균형 100개·전사 중복 제거 표본에서만 별도 진단했다. 이 결과는 단일 여성
성우이고 model card가 학습 데이터를 밝히지 않아 오염 가능성을 배제할 수 없으므로
Hi,KIA 순위에는 합치지 않는다.

- accuracy 0.3400
- macro-F1 0.2349
- balanced accuracy 0.3400
- warm 평균 2.3546초, p95 4.8577초
- fear와 surprise recall 0

이 checkpoint는 현재 AI-Hub 286 표본에 적합하지 않아 최종 후보에서 제외했다.

## 9. 한계와 해석

- Hi,KIA는 총 5.22분, 8화자, 동일 짧은 기동어의 연기 음성이다.
- 사람 다수결과 의도 라벨 일치가 67.62%라서 0.65 전후 모델 차이를 과도하게 해석하면 안 된다.
- 최종 hosted run은 비용·시간상 조합당 1회다. 모델 비결정성 반복 분산은 측정하지 못했다.
- LOSO 화자가 8명뿐이라 bootstrap CI가 넓다.
- 현재 데이터에는 K-ToBI식 억양 gold가 없다. F0/문말 기울기 그룹은 파생 slice일 뿐이다.
- Claude/Codex에는 원시 오디오가 아니라 고정 음향 요약이 입력됐다.
- HF 두 트랙은 학습 방식과 입력이 달라 완전한 동일 조건 비교가 아니다.

따라서 이 결과가 지지하는 결론은 “고정된 한국어 기동어의 화자 독립 연기 감정
분류”까지다. 일반 한국어 감정·지역 억양·자연 대화 성능을 주장하려면 CADKES 또는
대규모 자연 대화의 speaker-disjoint 외부 평가가 필요하다.

## 10. 재현 산출물

- 실행 계획: `korean-emotion-model-benchmark-plan-20260723.md`
- full public input: `artifacts/inputs/hikia/full.input.json`
- private gold: 라이선스·로컬 경로 보호를 위해 미포함. 최종 result의 prediction row에
  채점에 사용한 gold와 opaque ID가 포함됨
- smoke leaderboard: `artifacts/results/hikia/smoke-leaderboard.json`
- 64개 baseline/optimized leaderboard: `development64-leaderboard.json`,
  `development64-optimized-leaderboard.json`
- final Fable/Sol baseline/optimized: `artifacts/results/hikia/final-*.json`
- 추가 final Terra/Luna/Opus/Sonnet/Haiku:
  `artifacts/results/hikia/final-optimized-*.json`
- paired bootstrap: `artifacts/results/hikia/paired-*.json`
- 단일 요청 latency: `artifacts/results/hikia/latency-single3-summary.json`
- 추가 단일 요청 latency:
  `artifacts/results/hikia/latency-single3-expanded-summary.json`
- HF 결과: `artifacts/results/hikia/hf-*.json`,
  `artifacts/results/aihub286/jungjongho-ser-5class-n100.json`
- 평가 코드와 테스트: `src/poc/emotion_bench/`,
  `tests/test_emotion_bench.py`

## 11. 공식 문서 기준

- OpenAI model/가격: <https://developers.openai.com/api/docs/models/compare>
- Anthropic model 개요: <https://platform.claude.com/docs/en/about-claude/models/overview>
- Anthropic 가격: <https://platform.claude.com/docs/en/about-claude/pricing>
- Hugging Face Wav2Vec2 입력·출력: <https://huggingface.co/docs/transformers/model_doc/wav2vec2>
- Korean Wav2Vec2 model card: <https://huggingface.co/Kkonjeong/wav2vec2-base-korean>
- Korean SER checkpoint card: <https://huggingface.co/jungjongho/wav2vec2-xlsr-korean-speech-emotion-recognition>
