# 한국어 억양·감정 모델 벤치마크 계획

- 확정일: 2026-07-23
- 목표: 한국어 음성의 감정 분류 정확도, F1, 응답 지연을 재현 가능하게 비교하고 비용 대비 개선안을 찾는다.
- 결론 범위: 데이터셋별 결과를 분리한다. 서로 다른 라벨·화자·녹음 조건의 점수를 하나의 종합 정확도로 합치지 않는다.

## 1. 데이터 적합성 게이트

| 데이터셋 | 현재 상태 | 정식 순위 사용 | 허용되는 결론 |
|---|---|---:|---|
| Hi,KIA | 488개, 8화자, 4감정, 공식 화자 홀드아웃 split | 예, 주 평가 | 고정 기동어의 화자 독립 연기 감정 분류 |
| AI-Hub 286 | 22,087개, 7감정, 전문 여성 성우 1명 | 예, 보조 평가 | 단일 화자·통제 문장 조건의 감정 분류 |
| AI-Hub 71631 sample | 27,533 발화 라벨, 추출 WAV 6개, 중첩 구간 다수 | 아니오 | 세그멘테이션 수정 후 자연 대화 외부 검증 후보 |
| Daje Korean TTS | 감정·억양 50개, 합성 화자 1명, subtype별 1개 | 아니오 | 프롬프트 준수 challenge/smoke |

정식 실행 전 필수 조건:

1. 입력에서는 파일명, 디렉터리, 지시문, 라벨 필드를 제거하고 opaque ID만 사용한다.
2. WAV decode, 실제 헤더의 sample rate/channel, 체크섬, 라벨 누락을 검사한다.
3. Hi,KIA의 완전 중복 `F5_S03_1_a`/`F5_S03_4_a`는 하나만 채점한다.
4. Hi,KIA는 공식 8-fold leave-one-speaker-out을 따른다.
5. AI-Hub 286은 동일 정규화 전사가 train/dev/test를 넘지 않도록 text-group split한다.
6. AI-Hub 원본과 파생 row-level 데이터는 외부로 배포하지 않는다.
7. Daje 라이선스 메타데이터 충돌이 해소되기 전에는 내부 평가에만 쓴다.

## 2. 비교 트랙

### Track A — 공통 표현

Claude Code, Codex, Hugging Face 호환 분류기에 같은 정보를 준다.

- opaque item ID
- 고정된 음향 특징 JSON
- 전사가 있는 데이터셋은 같은 전사
- 라벨 정의와 같은 JSON 출력 스키마

음향 특징은 duration, F0 평균/표준편차/범위, 문말 F0 기울기, intensity 평균/표준편차,
voiced ratio, 발화·조음 속도, 휴지 수·총길이·최장길이다. 화자별 z-score는 라벨을
사용하지 않고 산출하며 raw 값과 함께 제공한다.

이 트랙만 Claude/Codex/HF 간 같은 입력 증거에 대한 직접 비교로 해석한다.

### Track B — 원시 음성

Hugging Face 음성 모델은 WAV를 직접 받는다. Claude Code 2.1.218과 Codex CLI
0.144.6은 현재 환경에서 audio attachment를 제공하지 않으므로 이 트랙의 HF 결과와
Track A 결과를 하나의 모델 순위로 합치지 않는다.

## 3. 후보와 조합

개발 패널에서 아래 조합을 먼저 스크리닝한다.

- Claude Code: `fable`, `opus`, `sonnet` × `low`, `medium`, `high`
- Codex: `gpt-5.6-sol`, `gpt-5.6-terra`, `gpt-5.6-luna` × `low`, `medium`, `high`
- HF raw audio: 한국어 음성 사전학습 encoder의 frozen embedding + 동일한 선형 분류기
- 진단 baseline: 음향 특징만 사용하는 class-weighted logistic regression

`xhigh`와 `max`는 구조화된 4분류 개발 패널에서 `high`가 포화되지 않을 때만 추가한다.
Codex `ultra`는 다중 에이전트 모드이므로 단일 모델 effort 비교에서 제외한다.

## 4. 단계적 실행과 병렬화

### Wave 1 — 계약·데이터

- 전체 WAV 헤더·체크섬 감사
- opaque manifest와 고정 item-set digest 생성
- 특징 추출 결정성 검사
- 모델/effort 접근성 probe

### Wave 2 — 병렬 정확도 스크리닝

- 16개 contract smoke
- 64개 화자·감정 균형 개발 패널
- 공급자별 조합을 독립 process로 병렬 실행
- invalid > 5%, 라벨 비호환, 지배적으로 낮은 조합 제거

### Wave 3 — 잠긴 정식 평가

- 공급자별 상위 조합을 Hi,KIA 중복 제거 전체셋에 실행
- hosted 모델은 cold repeat 3회
- deterministic HF inference는 1회, 학습 head는 seed 5개
- AI-Hub 286은 별도 text-grouped 보조 결과로만 보고

### Wave 4 — 지연

정확도 job과 달리 지연 job은 공유 자원 경합을 피하도록 후보별로 격리한다.

- cold start와 warm steady state 분리
- concurrency 1을 기준으로 평균, p50, p95, max 측정
- 여유가 있으면 2/4 concurrency의 처리량·오류율 추가
- enqueue 직전부터 schema-valid prediction까지 end-to-end 시간 측정
- retry와 backoff도 effective latency에 포함

### Wave 5 — 최소 60분 개선 연구

1. baseline 실행
2. 혼동행렬·invalid·지연·slice 분석
3. 공식 문서, 모델 카드, 원 논문에서 주 실패 원인 조사
4. 후보별 변경을 하나만 적용
5. 같은 개발 item을 새 experiment ID로 재실행
6. paired delta와 비용/지연 회귀를 비교

공통 프롬프트 baseline과 후보별 최적화 결과는 서로 덮어쓰지 않는다.

## 5. 지표와 승자 규칙

필수 지표:

- accuracy
- macro-F1 (주 품질 지표)
- weighted-F1
- balanced accuracy/UAR
- 클래스별 precision/recall/F1/support
- confusion matrix
- invalid/abstention/coverage
- 평균, p50, p95, max latency

최종 invalid/timeout/illegal label은 intention-to-treat 원칙으로 오답 처리한다.
Hi,KIA 신뢰구간은 화자 cluster bootstrap, AI-Hub 286은 text-group bootstrap을 쓴다.
차이는 paired cluster bootstrap으로 비교하고 실질 차이 기준은 macro-F1 0.02로 둔다.

선정 순서:

1. final invalid rate 1% 이하
2. 자연 인간 음성 macro-F1 우위 또는 0.02 이내 비열등
3. 평균·p95 latency
4. 유효 예측당 실제 비용 또는 API-equivalent 비용

차이가 불확실하면 단일 우승자를 강제하지 않고 품질-지연-비용 Pareto 후보를 남긴다.

## 6. 알려진 한계

- Hi,KIA는 5.22분의 고정 기동어이며 사람 다수결과 의도 라벨의 일치도도 67.6%다.
- AI-Hub 286은 한 명의 성우만 포함하므로 화자 일반화를 말할 수 없다.
- 현재 로컬 데이터만으로 K-ToBI식 억양 범주의 정확도를 정식 평가할 수 없다.
- 음향 특징에서 파생한 상승/평탄/하강 그룹은 robustness slice이지 독립 gold가 아니다.
- CLI 벤치마크는 순수 API 모델뿐 아니라 CLI system prompt와 process startup도 포함한 시스템 비교다.
