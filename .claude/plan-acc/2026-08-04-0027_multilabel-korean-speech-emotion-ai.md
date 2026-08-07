# plan-acc: 한국어 음성 7감정 멀티라벨 평가 AI

**Date:** 2026-08-04T00:27:19+09:00

**Deadline:** 2026-09-16T23:59:59+09:00

**Archetype:** `ml-research` (ML Research & Pipeline)

**Confidence:** HIGH

**Selection method:** 모델·학습·데이터셋·라벨링·mAP·서버 추론 요구를 `plan-acc`의 6개 아키타입과 대조해 `ml-research`를 선택하고, 해당 템플릿의 모델·데이터·평가·재현성·배포 질문을 모두 확정했다.
**Implementation boundary:** 이 문서는 조사와 구현의 실행 계획이다. 사용자의 별도 실행 승인 전에는 아래 구현 작업을 시작하지 않는다.

## 1. 결정 요약

한국어 원시 음성만 듣고 7개 감정의 독립 점수와 감정별 판정을 반환하는 서버 프로토타입을 만든다. 모델은 텍스트, STT 결과, 상황·인물·대화 이력을 입력으로 사용하지 않는다.

- 감정: `anger`, `sadness`, `neutral`, `happiness`, `fear`, `disgust`, `surprise`
- 출력: 감정별 독립 점수 `[0, 1]`; 합은 1일 필요가 없고 복수 감정이 동시에 높을 수 있다.
- 학습 정답: 평가자별 선택을 감정별 평균한 soft target
- soft-score 주 지표: class-macro Brier score
- 운영 판정 주 지표: 감정별 threshold 적용 후 macro-F2
- 순위 성능 게이트: macro-mAP와 감정별 AP
- 서버 입력: 최대 5분·50MB의 전체 음성 파일
- 전체 파일 처리: 30초 이하 창으로 전 구간을 분석하고 전체 길이 종합 점수를 산출
- 감정 변화: 적격 시간 라벨이 있을 때만 파일 끝의 최대 30초에 대해 타임라인 제공
- 성능: 동시 5건에서 1분 음성 100건 중 95건을 업로드 완료 후 5초 이내 JSON으로 반환
- 원음: 전체 원음 저장; 서비스 원음은 30일 후 자동 삭제, 사용자 요청 시 즉시 삭제
- 학습 이용: 별도 동의된 복사본만 허용하고 서비스 원음과 물리적·논리적으로 분리
- 학습 데이터 원음: 라이선스·동의가 유효한 동안 보관하고 철회·만료 시 격리·삭제 및 영향받은 상업 모델 재학습 여부를 lineage로 판정
- 상업화: 상업 사용 가능 데이터/모델과 연구 제한 데이터/모델을 처음부터 별도 계보로 관리
- 외부 유료비: 2026-09-16까지 총 200,000원 이하
- 최종 상태: 모든 출시 게이트를 통과하면 `release-approved`; 연구를 완료했지만 지표·라이선스·지연 중 하나라도 실패하면 `research-complete/model-not-approved`로 종료하고 배포하지 않는다.

## 2. 사용자 Q&A로 확정된 사항

### 모델과 범위

- 조사 → 베이스라인 → 후보 벤치마크 → 모델 선정 → 감정 점수화 서버 프로토타입까지 수행한다.
- STT는 클라이언트 온디바이스 구성요소이며 이 연구에서 구현하지 않는다.
- Google STT는 사용하지 않는다. 추가 합성음성은 LLM 대본과 Google TTS로 만든다.
- 텍스트 기반 화용 적절성 LLM과 음성-텍스트 일관성 평가 AI는 이 계획에서 구현하지 않는다.
- 학습·평가 기준 음성은 한국어 네이티브 화자의 표준적 억양이며, 외국인 화자 일반화 성능은 주장하지 않는다.
- 고용·신용·보험·의료 등 고위험 판단에 사용하지 않는다.

### 라벨과 평가

- 단일 정답 분류나 top-k가 아니라 true multilabel 문제로 다룬다.
- 평가자 불일치는 제거 대상이 아니라 감정이 음성에 드러나는 정도를 나타내는 신호로 보존한다.
- AI-Hub 263의 평가자 5명과 신규 인간 평가자 4명의 선택 평균을 soft target으로 사용한다.
- 인간 평균이 최종 gold다. GPT-5.6과 Claude 최신 모델의 평가는 출처를 분리해 보조 정보로만 저장한다.
- 희소 감정인 놀람·혐오·공포·기쁨의 민감도를 높이되, precision을 무제한 희생하지 않는다.
- 감정 강도 `0/1/2`는 AI-Hub 공식 의미를 확인한 뒤 데이터 계약에 고정한다.

### 데이터와 분할

- AI-Hub 263에는 신뢰할 수 있는 화자·세션 ID가 없으므로 이를 모델 입력으로 복구하지 않는다.
- 동일 정규화 전사와 수집 release가 학습과 평가에 섞여 생기는 누수를 차단한다.
- release holdout 결과는 수집 배치 일반화로만 해석하며, 미등록 화자 일반화로 주장하지 않는다.
- 상업 사용 조건이 불명확하거나 제한된 데이터도 연구 전용 트랙에는 사용할 수 있다.
- 제한 데이터를 나중에 디렉터리에서 삭제해도 이미 학습한 가중치는 깨끗해지지 않으므로 상업 후보 모델은 처음부터 상업 사용 가능 데이터만으로 별도 학습한다.

### 운영·비용·하드웨어

- 서버가 1분 파일을 받으면 60초 전부를 수신·저장·분석한다. 끝 30초 제한은 선택적 변화 타임라인에만 적용한다.
- 원시 음성을 외부 모델 API에 보내는 것은 허용되지만, 공급자 약관·보관·지역·비용·동의 게이트를 통과해야 한다.
- M4 Pro 24GB 통합 메모리와 100GiB 이상 여유 공간을 주 개발기로 사용하고, M1 Pro 32GB를 보조 검증기로 사용할 수 있다.
- CUDA 학습용 GPU 임대가 가능하다.
- 200,000원에는 Google TTS, GPU 임대, 기타 유료 모델 API, 신규 유료 storage와 egress가 모두 포함된다.
- 인간 노동비와 기존 Codex·Claude 구독은 200,000원에서 제외하지만 사용량과 API-equivalent 비용은 실험 기록에 남긴다.
- 실험은 로컬 MLflow와 커밋 가능한 JSON/Markdown 요약으로 전부 기록한다.

## 3. 범위와 비범위

### 포함

1. 데이터·라벨·라이선스·모델·비용·시간 라벨 데이터 조사
2. AI-Hub 263 평가자 원자료를 보존한 멀티라벨 soft-target 변환
3. 누수 방지 split과 잠긴 평가 프로토콜
4. 음향 베이스라인, frozen encoder, 부분 미세조정 후보 비교
5. 불균형 손실·sampling·합성음성 증강 ablation
6. 사람 4인 라벨과 AI 보조 평가의 분리된 provenance
7. calibration, 감정별 threshold, locked test 평가
8. 전체 파일 windowing·aggregation과 선택적 끝 30초 타임라인
9. 동시 5건 서버 API, 원음 보관·자동 삭제·즉시 삭제
10. 상업 후보와 연구 전용 모델의 완전 분리
11. 재현 환경, 실험 추적, 비용 원장, 모델·데이터 카드와 최종 보고서

### 제외

- 온디바이스 STT 자체의 정확도 개선 또는 서버 STT 구현
- 자막 기반 화용 적절성 LLM
- 음성 감정과 자막 의미의 일관성 평가 및 이유 생성
- 외국인 한국어 음성에 대한 성능 주장
- AI-Hub 263의 화자 ID를 추측해 생성하는 작업
- 화자 식별, diarization, 생체 인증
- 적격 시간 라벨 데이터가 없는 상태에서 감정 변화 모델을 억지로 구현하는 작업
- 앱 UI, 사용자 계정·결제, 채팅방 백엔드 전체 구현
- 고위험 자동 의사결정 사용

## 4. 시스템 처리 계약

```mermaid
flowchart LR
    A["전체 음성 파일 수신<br/>최대 5분·50MB"] --> B["포맷·길이·무음·손상 검사"]
    B --> C["암호화 원음 저장<br/>서비스 원음 30일"]
    B --> D["30초 이하 분석 창으로 전 구간 분할"]
    D --> E["오디오 전용 멀티라벨 감정 모델"]
    E --> F["전 구간 점수 aggregation"]
    F --> G["감정별 calibration·threshold"]
    G --> H["전체 파일 종합 JSON"]
    E --> I{"적격 시간 라벨 모델 존재?"}
    I -->|예| J["파일 끝 최대 30초 변화 타임라인"]
    I -->|아니오| K["timeline=null<br/>deferred 사유 반환"]
    J --> H
    K --> H
```

### 4.1 길이 처리 예시

- 18초 파일: 18초 전체를 한 창으로 분석하고, 타임라인이 활성화되면 18초 전체를 반환한다.
- 60초 파일: `0–30초`, `30–60초`를 모두 분석해 60초 전체 종합 점수를 만든다. 타임라인은 `30–60초`만 반환한다.
- 5분 파일: 30초 이하 창 10개로 전 구간을 분석한다. 길이별 목표는 `p95 ≤ 5초 × ceil(duration/60초)`로 두어 5분 파일은 25초 이내, 서버 hard timeout은 업로드 완료 후 30초다.
- 5분 초과 또는 50MB 초과: 분석하지 않고 명시적 4xx 오류를 반환한다.

### 4.2 라벨과 학습 target

각 감정 `e`의 soft presence target은 다음과 같다.

```text
y_soft(e) = 해당 감정을 선택한 평가자 수 / 전체 유효 평가자 수
```

- AI-Hub 263: 평가자별 단일 감정을 7차원 one-hot으로 바꾼 뒤 5명 평균
- 신규 4인 평가: 평가자별 복수선택 multi-hot을 평균
- 감정별 점수는 독립 sigmoid이며 `sum(scores) == 1` 제약을 두지 않는다.
- `neutral`도 다른 감정과 함께 선택될 수 있으며 이를 강제로 삭제하지 않는다.
- 불일치 표본도 Brier 학습·평가에서 제거하지 않는다.

hard metric용 감정별 gold는 사전에 고정된 평가 패널에서 다음 규칙으로 고정한다. AI-Hub 263은 유효 평가자 5명, 신규 데이터는 인간 평가자 4명이 모두 응답한 항목만 공식 평가에 사용한다.

| 선택 수 | hard gold | AP·F2 처리 |
|---:|---|---|
| 0명 | negative | 포함 |
| 1명 | ambiguous | 해당 표본×감정 셀만 mask |
| 2명 이상 | positive | 포함 |

따라서 4인 평가는 최소 2/4(50%), AI-Hub 263은 최소 2/5(40%)가 positive다. 평가자 수가 4명 또는 5명 이외인 불완전 항목에는 이 절대 표수 규칙을 적용하지 않고 quarantine한다. 이 규칙은 데이터 계약 버전과 함께 고정하고 test 결과를 본 뒤 바꾸지 않는다. 보조 민감도 분석에서는 한 표본의 실제 평가자 벡터를 반복 sampling해 annotator-resampled 지표와 신뢰구간을 보고한다.

### 4.3 강도 target

- 조사 단계에서 AI-Hub 공식 `0/1/2` 정의, 결측 표현, 감정 미선택 평가자의 강도 필드 의미를 원문 근거로 확정한다.
- `0`이 감정 부재라면 전체 평가자의 감정별 강도 평균을 사용한다.
- `0`이 약한 강도를 뜻하고 미선택이 별도 결측이라면 선택자만의 조건부 평균을 사용하고 미선택은 mask한다.
- 공식 의미를 입증하지 못하면 presence 모델은 계속 진행하되 강도 head와 API의 `intensity` 필드는 `deferred: official intensity semantics unverified`로 제외한다. 추측 매핑은 금지한다.

### 4.4 JSON 응답 계약

```json
{
  "request_id": "opaque-id",
  "audio_id": "opaque-id",
  "audio_duration_sec": 60.0,
  "analyzed_duration_sec": 60.0,
  "window_count": 2,
  "emotion_scores": {
    "anger": 0.0,
    "sadness": 0.0,
    "neutral": 0.0,
    "happiness": 0.0,
    "fear": 0.0,
    "disgust": 0.0,
    "surprise": 0.0
  },
  "emotion_decisions": {
    "anger": false,
    "sadness": false,
    "neutral": false,
    "happiness": false,
    "fear": false,
    "disgust": false,
    "surprise": false
  },
  "emotion_intensity": null,
  "timeline": null,
  "timeline_status": "deferred",
  "low_confidence": false,
  "warnings": [],
  "model_version": "...",
  "calibration_version": "...",
  "thresholds_version": "...",
  "raw_audio_delete_at": "..."
}
```

- 낮은 신뢰도라도 단일 감정을 강제하지 않고 점수와 `low_confidence=true`를 함께 반환한다.
- 손상·무음·지원하지 않는 형식은 점수를 꾸며내지 않고 오류 코드와 원인을 반환한다.
- API 로그에는 원음, 전사, 개인정보를 남기지 않는다.

## 5. 데이터 역할과 계보

### 5.1 현재 확인된 데이터

| 데이터 | 집계 규모 | 역할 | 허용되는 결론 |
|---|---:|---|---|
| AI-Hub 263 | 43,991개·약 73.65시간·7감정·평가자 5명 | 주 학습·주 평가 후보 | 자연 한국어 대화의 release 간 일반화; 화자 일반화는 주장하지 않음 |
| AI-Hub 263 `keep` | 28,916개·약 45.96시간 | 기본 품질 트랙 | 품질 필터가 감정 분포와 독립적이지 않으므로 원본보다 우수하다는 주장 금지 |
| AI-Hub 286 | 22,087개·약 37.4시간·여성 성우 1명 | 통제 조건 보조/증강 후보 | 단일 화자·통제 문장 결과만 주장 |
| Hi,KIA | 중복 제거 487개·8화자·4감정 | smoke·외부 sanity | 고정 기동어·소규모 범위만 주장 |
| LLM 대본 + Google TTS | 신규 생성 | 희소 감정 train-only 증강 및 별도 synthetic challenge | 실제 인간 음성 test 대체 금지 |

AI-Hub 263의 이전 고합의 집계에서 sadness 10,992, anger 5,076, neutral 3,226, happiness 1,798, fear 1,595, disgust 1,253, surprise 454로 불균형이 크다. 이 수치는 T2에서 현재 manifest로 재계산해 digest와 함께 고정한다. 저합의 표본은 삭제하지 않고 soft target으로 활용한다.

### 5.2 물리적 분리

원시 데이터와 모델은 Git 밖에서 다음 두 계보로 분리한다.

```text
$KMANNER_DATA_ROOT/
├── commercial-compatible/
└── research-restricted/

$KMANNER_MODEL_ROOT/
├── commercial-candidate/
└── research-only/
```

서비스 원음도 목적별 저장소를 분리한다.

```text
service-raw-30d/       # 분석 목적, 30일 TTL
training-consented/    # 명시적 학습 동의 사본
```

각 데이터 버전에는 `dataset_id`, `version`, `usage_tier`, `source`, `license_url`, `license_snapshot_sha256`, `commercial_training_allowed`, `commercial_evaluation_allowed`, `redistribution_allowed`, `consent_basis`, `expiry`, `content_digest`를 기록한다. 하나라도 `unknown`이면 상업 트랙의 학습·calibration에서는 자동 제외하고 연구 제한 트랙에서만 격리한다. 학습은 금지하지만 상업 후보의 내부 평가만 허용되는 데이터는 `commercial_evaluation_allowed=true`일 때에만 가중치·calibration freeze 후 test로 사용할 수 있다.

### 5.3 split

본 연구의 AI-Hub 263 공식 benchmark protocol은 3개 release를 번갈아 test로 쓰는 3-fold release holdout이다.

1. 한 fold에서 release 1개 전체를 잠긴 test로 둔다.
2. test release에 등장하는 정규화 전사 group은 다른 두 release의 train/validation에서 전부 제외한다.
3. 남은 release 2개를 `split_seed=42`로 정규화 전사 group 단위 80% train, 20% validation으로 나눈다.
4. multilabel iterative stratification은 group을 깨지 않는 범위에서만 사용한다.
5. 각 파일은 전체 3-fold 중 정확히 한 번만 test 예측을 갖는다.
6. 모델·손실·증강·aggregation·calibration 후보와 선정 규칙을 세 fold의 validation만으로 고정한 뒤, 세 test release를 fold별로 한 번 실행한다. test 평균으로 후보를 다시 선택하지 않는다.
7. 최종 배포 가중치는 설계 고정 후 허용된 전체 train 데이터로 다시 학습하며, 성능 주장은 배포 가중치 자체가 아니라 잠긴 out-of-fold 결과에 근거한다.

AI-Hub 263에 화자·세션 ID가 없으므로 동일 화자 누수 여부는 검증할 수 없고 화자 일반화 성능을 주장하지 않는다. AI-Hub 286은 정규화 전사 group split의 별도 보조 결과만, Hi,KIA는 기존 공식 8화자 leave-one-speaker-out sanity 결과만 보고한다. TTS 파일은 모든 fold에서 train-only이며 validation/test digest와 한 건이라도 겹치면 실행을 실패시킨다.

## 6. 평가 프로토콜과 출시 게이트

### 6.1 주·보조 지표

| 축 | 주 지표 | 보조 지표 |
|---|---|---|
| soft 점수 품질 | class-macro Brier | 감정별 Brier, Brier Skill Score, macro-MAE, calibration plot/ECE |
| 운영 hard 판정 | macro-F2 | 감정별 precision/recall/F2, micro-F2, 최저 클래스 recall |
| threshold-free 순위 | macro-mAP | 감정별 AP, micro-mAP, annotator-resampled AP |
| 한 파일의 감정 집합 | sample-F2 | masked Jaccard, exact-match는 진단용만 |
| 강도 | 조건부 class-macro MAE | ordinal weighted kappa; 공식 의미 검증 시에만 |

단순 accuracy, AUROC, Hamming loss, exact-match는 불균형한 멀티라벨 문제의 주 지표로 사용하지 않는다. AI-Hub 263 test 지표에는 release를 층으로 유지한 정규화 전사 group bootstrap 95% CI, AI-Hub 286에는 정규화 전사 group bootstrap, Hi,KIA에는 화자 cluster bootstrap을 붙인다.

Brier는 ambiguous를 포함한 모든 유효 soft target에서, AP·mAP·F2는 1표 ambiguous 셀을 mask한 hard subset에서 계산한다. 후보 선택은 다음 순서로 고정해 서로 다른 표본 집합의 지표가 충돌해도 임의 판단하지 않는다.

1. invalid rate 1% 이하이고 감정별 precision 0.60 threshold가 feasible한 후보만 우선 pool에 둔다.
2. validation 목표를 모두 만족한 후보가 있으면 그 후보만 eligible로 둔다.
3. eligible 중 class-macro Brier가 가장 낮은 후보를 선택한다.
4. Brier 차이가 0.01 이내면 macro-F2, 이어 macro-mAP, 이어 p95 latency 순으로 선택한다.
5. validation 목표를 모두 만족한 후보가 없으면 같은 순서로 최선 후보 하나를 연구용 locked test에 보내되 `validation_gate_failed`를 고정하고 출시 후보로 승격하지 않는다.

### 6.2 목표

베이스라인은 validation에서 다음 순서로 측정한다.

1. 감정별 train prevalence를 그대로 출력하는 상수 예측
2. 현재 음향 특징을 사용한 one-vs-rest class-weighted logistic regression
3. 상업 사용 가능한 frozen speech encoder + 동일 sigmoid head

`best baseline`은 동일 split·동일 metric 코드로 측정한 위 후보 중 해당 지표 최선값이다. 목표는 다음과 같이 사전에 고정한다.

- class-macro Brier `≤ 0.95 × best baseline Brier`
- macro-F2 `≥ min(1.00, best baseline macro-F2 + 0.03)`
- macro-mAP `≥ max(0.80, best baseline macro-mAP + 0.03)`
- surprise·disgust·fear·happiness AP 각각 `≥ 0.80`
- surprise·disgust·fear·happiness recall 각각 `≥ 0.80`
- 모든 감정 중 최저 recall `≥ 0.65`
- 감정별 threshold는 validation에서 precision `≥ 0.60`인 후보 중 F2 최대값으로 선택
- 강도 head가 활성화되면 class-macro MAE `≤ 0.95 × best intensity baseline MAE`
- invalid prediction rate `≤ 1%`
- commercial candidate는 상업 배포 성능 주장에 사용할 수 있는 실제 인간 음성 test가 있고 `commercial_evaluation_allowed=true`여야 함

어떤 감정에서도 validation precision 0.60을 만족하는 threshold가 없으면 기준을 낮추지 않고 `threshold_infeasible`로 기록하며 출시 게이트를 실패시킨다. test support가 positive 50개 미만인 감정은 점추정과 CI를 보고하되 해당 감정의 0.80 목표 달성을 확정적으로 주장하지 않고 `underpowered`로 표시한다. 합성 test로 이 부족분을 메우지 않는다. AI-Hub 263이 상업 후보 평가에도 허용된다는 근거가 없고 별도 상업 평가 가능 실제 인간 음성 test도 없다면 연구 모델 평가는 계속하되 commercial status는 `commercial-evaluation-blocked`로 종료한다.

### 6.3 평가자 합의와 AI 보조 평가

- presence: 감정별 raw agreement와 Gwet AC1
- intensity: 공식 ordinal 의미가 확인되면 Krippendorff ordinal alpha
- human reference: 평가자 1명 대 나머지 평가자 평균을 leave-one-rater-out으로 계산
- AI 평가: `provider`, `requested_model`, `canonical_model`, `model_revision`, `date`, `input_modality`, `prompt_digest`, `scores`를 별도 저장
- AI가 원시 음성을 직접 듣지 못하고 음향 요약만 받은 경우 `input_modality=acoustic-summary`로 명시하고 인간 청취와 동등하다고 해석하지 않는다.
- AI 보조 평가의 인간 대비 macro-mAP가 0.80 이상이고 네 희소 감정 AP가 각각 0.75 이상이어도 공식 gold에 합치지 않는다. 통과 시 재검수 우선순위와 오류 분석에만 사용한다.

## 7. 모델·학습 연구 설계

### 7.1 조사할 후보

1. 음향 특징 one-vs-rest logistic regression
2. 한국어 또는 다국어 speech encoder frozen embedding + sigmoid head
3. 상업 호환 encoder의 상위 layer 또는 adapter 부분 미세조정
4. 저장공간·GPU·일정이 허용되는 최종 후보 1종의 full fine-tuning
5. 공개 SER checkpoint는 라벨 head와 학습 데이터·라이선스가 확인된 경우에만 진단 후보로 사용

모델명과 revision은 공식 문서·모델 카드·원 논문으로 조사하고, 다운로드 전 license, 가중치 크기, 추정 peak RAM/VRAM, 20% disk headroom을 표로 승인한다. 저장공간 확인만 통과하면 Hugging Face 모델 다운로드는 허용된다.

### 7.2 불균형 대응 ablation

- soft BCE baseline
- train soft-positive mass로 계산하고 상한을 둔 class-balanced soft BCE
- asymmetric focal loss
- 희소 감정 중심 batch sampler
- TTS 비율 `0%, 25%, 50%, 100%` of real positive mass; 한 감정에서 synthetic positive mass가 real positive mass를 초과하지 않음

낮은 threshold만으로 recall을 올리는 것을 방지하기 위해 모든 방법은 precision 0.60 제약, Brier, AP, false-positive slice를 함께 비교한다. class weight와 sampler 통계는 train에서만 계산한다.

### 7.3 긴 파일 aggregation

30초 이하 window score를 전체 파일 점수로 만드는 후보는 validation에서 비교한다.

- duration-weighted mean baseline
- max pooling
- noisy-OR
- 학습 가능한 attention pooling

선정 순서는 class-macro Brier가 가장 낮은 후보, Brier 차이 0.01 이내에서는 macro-F2가 높은 후보, 다시 동률이면 latency가 낮은 후보 순이다. test 결과를 보고 aggregation을 바꾸지 않는다.

## 8. 시간 변화 기능의 사전 결정 게이트

2026-08-06까지 다음 조건을 모두 만족하는 데이터를 찾은 경우에만 시간 변화 branch를 구현한다.

- 한국어 네이티브 음성
- 원음에 연결된 감정별 시작·끝 timestamp 또는 1초 이하 해상도의 frame label
- 실제 감정 변화가 있는 파일 50개 이상
- 7개 감정 각각 timed positive 20개 이상
- 라이선스와 동의가 해당 연구 트랙에 호환됨
- train/validation/test 누수 없는 분할이 가능함

통과하면 파일 끝 `min(30초, 전체 길이)`에 대해 2초 window·1초 hop의 점수 타임라인을 만들고, temporal macro-F2가 best temporal baseline보다 0.03 이상 높으며 median boundary error가 2초 이하인지 평가한다.

조건을 하나라도 만족하지 못하면 2026-08-06에 다음을 확정한다.

```text
timeline_status = deferred
reason = temporal emotion labels unavailable or ineligible
```

이 경우 시간 모델·타임라인을 구현 목록에서 제거하고, 전체 파일 종합 점수 모델과 API는 계속 진행한다. 합성 TTS 경계만으로 실제 한국어 음성 변화 성능을 주장하지 않는다.

## 9. 재현성·실험 기록·Claude Code 활용

### 9.1 재현 환경

- Python 3.12, `uv`, `uv.lock`
- PyTorch/Transformers, scikit-learn, FastAPI/Pydantic
- YAML 설정; 데이터 경로·모델 revision·loss·seed·split digest를 하드코딩하지 않음
- seed 5개: `17`, `42`, `101`, `916`, `2026`
- 모델 가중치: `safetensors` 우선, 설정·라벨·threshold·calibration JSON 동봉
- local MLflow `mlruns/`는 Git 제외, 각 run의 요약 JSON과 보고서는 커밋
- raw data·row-level AI-Hub manifest·모델 가중치·MLflow DB는 Git에 포함하지 않음

각 실험은 다음을 기록한다.

- run ID, parent run ID, 시작·종료 시각
- Git commit, Python·lockfile digest
- dataset IDs·versions·usage tiers·split digest
- model canonical ID·revision·license
- config·loss·class weights·augmentation ratio·seed
- 모든 주·보조 지표와 bootstrap CI
- thresholds·calibration·failure slice
- wall time·hardware·peak memory·storage
- 실제 비용과 API-equivalent 비용
- 산출물 checksum

### 9.2 Claude Code 역할 분담

- Haiku: 반복적인 연구 문서 목록화, MLflow·비용 로그 요약, AC 체크
- Sonnet 5: 구현 설계·테스트 케이스·patch proposal·코드 리뷰
- Opus 5: 데이터/평가 설계 freeze와 최종 보고서의 모순·과대주장 리뷰

토큰을 절약하기 위해 한 호출에는 질문 1개와 명시적 파일 최대 5개만 주고, 원문 전체 대신 집계 JSON·digest·변경 diff를 전달한다. 같은 조사는 이전 transcript와 결과 digest를 참조해 반복하지 않는다.

호출 규칙:

```bash
claude -p '<좁고 비식별화된 프롬프트>' \
  --model <haiku|sonnet|opus> \
  --output-format json \
  --tools 'Read,Glob,Grep'
```

- 원시 음성, row-level AI-Hub manifest, 개인정보, `.env`, 키·자격증명을 보내지 않는다.
- `--no-session-persistence`, `CLAUDE_CODE_SKIP_PROMPT_HISTORY`, `HOME`/`CLAUDE_CONFIG_DIR` override를 사용하지 않는다.
- JSON의 `is_error`, `result`, `duration_api_ms`, `total_cost_usd`, `modelUsage[].canonicalModel`을 run log에 저장한다.
- `total_cost_usd=0`이면서 `duration_api_ms=0`이면 모델 결과로 인정하지 않는다.
- 요청 alias와 canonical model이 다르면 canonical ID로 보고하고 특정 버전으로 잘못 표기하지 않는다.
- 현재 읽기 전용 위임 계약에서는 Claude가 직접 파일을 수정하지 않는다. Sonnet의 patch proposal은 Codex가 검토·적용하고 로컬 테스트를 실행한다.

## 10. 비용·하드웨어·저장소

### 10.1 외부 유료비 상한

초기 category cap은 다음과 같고, 사용하지 않은 금액은 원장에 사유를 남긴 뒤 다른 category로 이동할 수 있으나 총액 200,000원을 넘지 않는다.

| 항목 | 초기 cap |
|---|---:|
| GPU 임대 | 120,000원 |
| Google TTS | 40,000원 |
| 기타 유료 모델 API | 20,000원 |
| 신규 storage·egress | 20,000원 |
| **합계** | **200,000원** |

- 지출 80%: 신규 탐색 실험 중단, 최종 후보와 필수 검증만 허용
- 지출 90%: locked evaluation·API 부하검사·필수 저장비 외 지출 중단
- 지출 100%: 모든 metered 호출 hard stop
- 파일럿 1회 실측 단가로 전체 비용을 외삽한 뒤에만 대량 TTS·GPU run을 시작한다.
- Codex·Claude 구독 및 인간 노동비는 cap에서 제외하지만 별도 사용량·상당 비용을 기록한다.

### 10.2 실행 위치

- M4 Pro: 데이터 전처리, baseline, 소규모 MPS fine-tuning, API 개발, 주 저장 위치
- M1 Pro: CPU 재현·호환성·보조 부하검사
- 임대 CUDA GPU: MPS에서 메모리·속도 한계를 넘는 부분/full fine-tuning
- 다운로드 전 `required_model_bytes × 1.2 + working_set`이 실제 여유 공간보다 작아야 한다.
- cloud storage가 필요하면 원음 bucket의 암호화·TTL·egress 비용을 먼저 검증한다.

## 11. 계획 산출 구조

기존 `emotion-recognition` 주제 아래 새 study를 만든다.

```text
research/emotion-recognition/studies/multilabel-speech-emotion-scoring/
├── README.md
├── study.yaml
├── pyproject.toml
├── uv.lock
├── configs/
├── protocol/
│   ├── research-matrix.md
│   ├── data-contract.md
│   ├── labeling-guide.md
│   ├── evaluation-plan.md
│   └── api-contract.md
├── src/k_manner_emotion/
├── tests/
├── artifacts/
│   ├── inputs/          # 공개 가능한 집계·opaque 입력만
│   └── results/         # 지표·비용·digest
└── reports/
    ├── baseline-report.md
    ├── failure-analysis.md
    ├── commercial-readiness.md
    └── final-report.md
```

`research/registry.yaml`, `research/emotion-recognition/README.md`, `datasets/registry.tsv`의 메타데이터를 함께 갱신한다. 원시 음성·비공개 row-level manifest·가중치는 이 구조에 넣지 않는다.

## 12. 일정과 freeze

| 기간 | 단계 | 고정 산출물 |
|---|---|---|
| 08-04–08-06 | 계약·라이선스·시간 라벨 조사 | 연구 matrix, intensity 의미, timeline go/defer |
| 08-07–08-11 | 라벨 변환·데이터 계보·split | data contract, split digest, agreement report |
| 08-12–08-16 | 베이스라인·타당성 | 3종 baseline, 목표 공식 고정 |
| 08-17–08-22 | TTS 파일럿·4인 라벨·AI 보조 평가 | cost gate, annotation version |
| 08-23–08-31 | 모델·불균형·aggregation 실험 | 후보·loss·증강·aggregation freeze |
| 09-01–09-04 | calibration·threshold freeze | calibration/threshold digest |
| 09-05–09-07 | locked test 1회 | final out-of-fold prediction·지표 |
| 09-08–09-12 | API·보관·부하·상업 clean run | server image, load/retention report |
| 09-13–09-16 | 실패 분석·재현·최종 문서 | final report, model/data cards, handoff |

08-31 이후 test를 보지 않은 변경만 허용하며, 09-05 이후 모델·threshold 변경은 현재 test 결과를 개선하는 데 사용하지 않는다. 변경이 필요하면 새 dataset version과 새 locked test가 필요한 후속 연구로 기록한다.

## 13. 작업 목록과 Acceptance Criteria

### T0. 연구 study와 재현 환경 생성

- **기간 / Effort:** 08-04, S
- **Given:** 기존 study template, `ser-model-benchmark`의 `uv`·테스트 구조, 본 계획이 승인되어 있다.
- **When:** `multilabel-speech-emotion-scoring` study와 Python 3.12 환경을 생성한다.
- **Then:** 11절 구조, `study.yaml`, registry 항목, `pyproject.toml`, `uv.lock`, seed/config loader, 기본 테스트가 존재한다.
- **Verification:** `uv sync --locked`, `uv run pytest -q`, registry YAML parse가 모두 성공한다.
- **Negative:** WAV, row-level manifest, `.env`, 모델 가중치가 Git 추적 또는 stage되면 검증이 실패해야 한다.
- **Termination:** clean environment에서 기본 test green, study status `active`, raw/model Git 추적 0건.

### T1. 공식 자료 조사와 라이선스·시간 라벨 gate

- **기간 / Effort:** 08-04–08-06, M
- **Given:** AI-Hub 263/286, Hi,KIA, Google TTS, 후보 encoder, 후보 시간 라벨 데이터의 식별자가 있다.
- **When:** 공식 데이터 페이지·약관·모델 카드·원 논문·공식 가격 문서만으로 조사 matrix를 채운다.
- **Then:** 데이터/모델마다 license snapshot, 상업 학습 가능 여부, 상업 후보 평가 가능 여부, redistribution, intensity 의미, 크기, 하드웨어, 가격, 시간 라벨 적격 여부가 증거 URL·조회일·digest와 함께 기록된다.
- **Verification:** schema validator가 필수 셀 100%와 URL·조회일·snapshot digest 존재를 검사하고, 모델별 disk headroom 계산이 M4 실제 여유 공간 이하임을 확인한다.
- **Negative:** 약관이 불명확하거나 출처가 블로그뿐이면 `commercial-compatible`로 표시할 수 없어야 한다. 적격 시간 라벨 조건 하나라도 실패하면 timeline 구현을 시작할 수 없어야 한다.
- **Termination:** 08-06까지 각 항목이 `commercial-compatible`, `research-restricted`, `excluded` 중 하나이고 timeline은 `go` 또는 사유가 있는 `deferred`로 고정된다.

### T2. 멀티라벨·강도·평가자 데이터 계약

- **기간 / Effort:** 08-07–08-09, M
- **Given:** AI-Hub 263의 평가자별 감정·강도 필드와 신규 4인 복수선택 schema가 있다.
- **When:** one-hot/multi-hot 평균, hard gold mask, agreement, intensity 변환을 구현한다.
- **Then:** 유효 평가자 5/5 또는 4/4인 모든 항목에 7차원 `human_mean`, 유효 평가자 수, 원시 vote digest, hard gold/mask, agreement가 생성되고 합계 1 제약은 없다.
- **Verification:** 0/1/2/4/5 vote fixture로 `0→negative`, `1→ambiguous`, `≥2→positive`와 soft 평균을 단위 테스트한다. 감정별 Gwet AC1과 raw agreement를 재계산한다.
- **Negative:** 평가자 수가 해당 데이터 계약의 5명 또는 4명과 불일치하거나, 허용 밖 감정, 강도 범위 밖 값, 결측 의미 불명확 항목은 조용히 0으로 바꾸지 않고 quarantine되어야 한다.
- **Termination:** 데이터 계약 version과 digest 고정, 전체 valid/quarantine 수와 soft-positive mass 분포 보고 완료.

### T3. 데이터 계보·누수 방지 split 고정

- **기간 / Effort:** 08-09–08-11, M
- **Given:** 품질 상태, release, 정규화 전사, usage tier, TTS 여부가 있는 private manifest가 있다.
- **When:** 3-fold release holdout과 fold별 grouped 80/20 train/validation을 생성한다.
- **Then:** 모든 real 항목은 fold마다 정확히 한 역할을 가지며 전체 fold에서 test 1회, test와 train/validation 사이의 동일 정규화 전사 group 교차 0건, synthetic validation/test 0건이다.
- **Verification:** split validator가 release 경계를 넘는 ID·audio checksum·normalized transcript group overlap 0과 class support를 검사하고, 동일 `split_seed=42`로 5회 재생성한 digest가 일치하는지 확인한다.
- **Negative:** usage tier가 다른 파일의 checksum 중복, 동일 전사 누수, release test 혼입, synthetic test가 하나라도 발견되면 split freeze가 실패해야 한다.
- **Termination:** private split manifest와 공개 집계 report의 SHA-256 고정, test 접근 권한 read-lock 적용.

### T4. 베이스라인과 목표 타당성 측정

- **기간 / Effort:** 08-12–08-16, M
- **Given:** 잠긴 split, metric contract, acoustic feature code, license가 확인된 frozen encoder가 있다.
- **When:** prevalence, one-vs-rest logistic, frozen encoder+sigmoid baseline을 validation에서 실행한다.
- **Then:** 각 후보의 Brier, F2, mAP, 감정별 AP/precision/recall/F2, latency, memory, cost와 seed 분산이 MLflow에 기록된다.
- **Verification:** 같은 commit·config·seed 재실행의 metric delta가 `1e-6` 이하인 deterministic baseline과, deep baseline seed 5개 결과·95% CI가 생성된다.
- **Negative:** gold label을 모델 입력 feature로 넣거나 test release를 class weight·normalization·학습 계산에 사용하면 실행이 실패해야 한다.
- **Termination:** `best baseline`과 6.2 목표 공식이 immutable evaluation config로 고정되고 baseline report가 생성된다.

### T5. Google TTS 증강과 인간·AI 분리 평가

- **기간 / Effort:** 08-17–08-22, L
- **Given:** 실제 train soft-positive mass, 희소 감정별 부족량, Google TTS 약관·단가, 라벨링 guide가 확정되어 있다.
- **When:** LLM 대본+Google TTS pilot을 만들고 인간 4명이 각 파일을 복수선택·강도 평가하며 GPT/Claude 보조 평가를 별도 실행한다.
- **Then:** synthetic positive mass는 감정별 real positive mass 이하이고, 인간 vote/mean과 AI provider별 score가 합쳐지지 않은 별도 필드로 저장된다.
- **Verification:** 파일럿 단가 외삽, 4/4 인간 응답 완전성, voice·대본 중복, train-only digest, AI model canonical ID와 input modality를 자동 검사한다.
- **Negative:** 인간 평균 대신 AI 점수만 있는 파일, TTS가 validation/test에 포함된 파일, cap을 넘는 생성 요청, 원시 음성이 Claude Code 프롬프트에 포함된 요청은 학습 입력으로 승인되지 않아야 한다.
- **Termination:** 비용 gate 통과, human agreement report, synthetic dataset card와 `0/25/50/100%` ablation 입력 버전 고정.

### T6. 후보 모델·불균형·aggregation 실험

- **기간 / Effort:** 08-23–08-31, XL
- **Given:** baseline, 후보 license matrix, train-only TTS 버전, 30초 window pipeline이 있다.
- **When:** frozen/partial/full fine-tuning 후보와 soft BCE/class-balanced BCE/asymmetric focal, sampler, TTS ratio, aggregation을 단계적으로 비교한다.
- **Then:** 각 실험은 한 번에 한 요인만 바꾸고 parent baseline 대비 metric·latency·비용 delta를 기록한다. 최종 후보는 6.1의 전체 후보 선정 순서와 7.3의 aggregation tie-break를 함께 적용해 고정한다.
- **Verification:** MLflow run graph에 config diff, seed 5개, checkpoint digest, dataset lineage, peak memory, cost가 모두 존재하고 test split 접근 로그가 0건이다.
- **Negative:** 희소 recall만 올랐지만 precision 0.60을 만족하지 못하거나 Brier가 악화된 후보를 우승자로 선택할 수 없어야 한다. 연구 제한 데이터가 섞인 checkpoint를 commercial 후보로 표시할 수 없어야 한다.
- **Termination:** 08-31까지 commercial-candidate와 research-only 각각 최대 1개 후보, loss, TTS ratio, aggregation이 freeze되고 미선정 checkpoint는 보존 정책에 따라 정리 목록화된다.

### T7. Calibration·threshold·locked test

- **기간 / Effort:** 09-01–09-07, L
- **Given:** freeze된 후보와 untouched fold test, validation prediction이 있다.
- **When:** validation에서 Brier가 가장 낮은 calibration을 고르고 precision 0.60 제약하에 감정별 F2 threshold를 고정한 뒤 test를 한 번 실행한다.
- **Then:** threshold·calibration digest, out-of-fold prediction, 주·보조 지표, support, bootstrap 95% CI, 인간 reference가 생성되며 이 결과는 후보 재선정에 사용되지 않는다.
- **Verification:** audit log가 test item별 prediction 1개, threshold freeze 시각이 test 시작보다 앞섬, metric 재계산 digest 일치를 확인한다.
- **Negative:** threshold infeasible 감정의 precision 제약을 자동 완화하거나 test 결과로 threshold·모델을 다시 고르면 검증이 실패해야 한다.
- **Termination:** 모든 6.2 게이트의 pass/fail/underpowered가 기록되고 test report가 immutable artifact로 저장된다.

### T8. 감정 변화 branch의 결정적 처리

- **기간 / Effort:** 결정 08-06; `go`인 경우 08-23–09-04, M
- **Given:** T1의 timeline eligibility 결과가 있다.
- **When:** `go`면 timed dataset으로 끝 30초 temporal model을 학습·평가하고, `deferred`면 API schema와 문서에서 nullable timeline·사유만 구현한다.
- **Then:** 두 branch 중 정확히 하나만 활성화된다. `go`이면 temporal macro-F2 delta와 boundary error, `deferred`이면 증거 matrix와 제외 기록이 존재한다.
- **Verification:** feature flag와 study status validator가 동시 활성화나 사유 없는 비활성화를 거부한다.
- **Negative:** synthetic TTS 경계만으로 `real-speech timeline supported`를 표기하거나 시간 gold 없이 boundary metric을 만들면 실패해야 한다.
- **Termination:** `timeline_status=available`과 기준 통과 결과 또는 `timeline_status=deferred`와 고정 사유 중 하나가 최종 API contract에 반영된다.

### T9. 전체 파일 windowing과 종합 점수 파이프라인

- **기간 / Effort:** 09-05–09-09, M
- **Given:** freeze된 window model·aggregation·calibration·threshold가 있다.
- **When:** 0.1초부터 5분까지 fixture를 입력한다.
- **Then:** 모든 유효 오디오 구간이 정확히 한 번 이상 분석되고, 종합 점수는 전 window를 사용하며, 타임라인은 끝 최대 30초만 포함한다.
- **Verification:** 첫 30초에만 target tone이 있는 60초 fixture와 끝 30초에만 있는 fixture 모두에서 `analyzed_duration_sec=60`, `window_count=2`, 전체 window provenance를 assert한다.
- **Negative:** 60초 파일의 앞 30초를 버리거나, 5분 초과/50MB 초과/손상 파일을 정상 200으로 처리하면 테스트가 실패해야 한다.
- **Termination:** duration boundary·aggregation·error fixtures 전부 green, inference artifact checksum 고정.

### T10. 서버 API·보관·삭제·부하검사

- **기간 / Effort:** 09-08–09-12, L
- **Given:** 전체 파일 inference pipeline과 암호화 storage adapter가 있다.
- **When:** `POST /v1/emotion:analyze`, health, 권한 있는 deletion interface를 구현하고 1분 fixture 100건과 5분 fixture 20건을 concurrency 5로 실행한다.
- **Then:** 1분 요청은 95건 이상이 업로드 완료 후 5초 이내, 5분 요청은 20건 중 19건 이상이 25초 이내 schema-valid JSON이며 전체 오류율 1% 이하이고 원음에는 30일 TTL과 owner-scoped deletion metadata가 붙는다.
- **Verification:** 부하검사 3회, 길이별 `p95 ≤ 5초 × ceil(duration/60초)`, JSON schema test, 30일 clock-forward 자동삭제 test, 즉시 삭제 및 재조회 404, storage encryption·access log checklist를 실행한다.
- **Negative:** 5분/50MB 초과, codec spoof, zero-length, decode failure는 명시적 4xx여야 한다. 다른 owner의 삭제, 삭제 후 inference 재사용, raw payload logging은 실패해야 한다.
- **Termination:** load/retention/security report, container image digest, p95·error·비용 gate가 모두 고정된다.

### T11. 상업 clean 모델과 provenance 차단

- **기간 / Effort:** 09-10–09-13, M
- **Given:** usage tier가 검증된 데이터, model license, freeze된 config가 있다.
- **When:** 상업 가능 데이터만으로 commercial candidate를 재학습·export하고 research-only 모델과 비교한다.
- **Then:** commercial artifact의 train·fine-tune·calibration lineage에 `research-restricted`가 0건이고, 상업 성능 주장에 사용한 test는 `commercial_evaluation_allowed=true`이며 별도 모델 카드·data card·SBOM이 생성된다.
- **Verification:** provenance scanner가 dataset/version/checkpoint parent 전부 추적하고 restricted digest fixture를 주입하면 export를 차단한다.
- **Negative:** 제한 데이터로 pretrain/fine-tune/calibrate한 checkpoint를 파일 이동이나 이름 변경만으로 commercial로 표시할 수 없어야 한다.
- **Termination:** `commercial-readiness.md`가 license·metric·latency·privacy 각 gate를 pass/fail로 명시하고 export digest를 기록한다.

### T12. 실패 분석·재현·최종 인수

- **기간 / Effort:** 09-13–09-16, M
- **Given:** locked 평가, API, 비용 원장, 모델·데이터 카드가 있다.
- **When:** fresh 환경에서 end-to-end 1회를 재현하고 오류 slice와 모든 AC를 감사한다.
- **Then:** 최소 5개 실패 범주(희소 감정 false negative, 희소 감정 false positive, 평가자 불일치, 저음량/클리핑/잡음, 긴 파일 aggregation)를 정량·정성 분석하고 최종 상태를 판정한다.
- **Verification:** `uv sync --locked`, 전체 test, E2E upload→JSON, MLflow run ID 조회, artifact checksum, budget 합계, `git ls-files` raw/model 검사, 문서 link checker가 모두 실행된다.
- **Negative:** 하나라도 실패한 출시 gate를 생략하거나 `release-approved`로 표기하면 인수 검사가 실패해야 한다.
- **Termination:** 2026-09-16까지 `final-report.md`, failure analysis, reproduction command, 비용 내역, 배포/비배포 판정과 후속 deferred 목록이 완료된다.

## 14. 전역 인수 기준

- [ ] 동일 평가 데이터에서 prevalence·acoustic·frozen-encoder baseline과 목표 수치가 모두 측정됨
- [ ] raw upload → validation → window inference → aggregation → calibration → threshold → JSON end-to-end 1회 성공
- [ ] local MLflow run ID와 커밋 가능한 요약 JSON이 존재
- [ ] seed 5개, 재현 명령, `uv.lock`이 커밋됨
- [ ] 실패 케이스 5종 이상 분석됨
- [ ] 모든 데이터·모델·TTS license 및 상업 호환성이 증거와 함께 검증됨
- [ ] raw audio·row-level manifest·모델 가중치·MLflow DB가 Git에 0건
- [ ] 사람 평균과 AI 보조 평가가 필드·파일·provenance에서 분리됨
- [ ] test item당 prediction 1개이며 test 후 tuning 0건
- [ ] 1분 음성 100건은 p95 5초 이하, 5분 음성 20건은 p95 25초 이하를 concurrency 5·오류율 1% 이하로 3회 재현
- [ ] 서비스 원음 30일 자동삭제·즉시 삭제·학습 별도 동의가 자동 테스트됨
- [ ] 외부 유료비가 200,000원 이하
- [ ] 상업 후보 lineage에 연구 제한 데이터가 0건
- [ ] 모든 품질·라이선스·지연·개인정보 gate 통과 시에만 `release-approved`

## 15. 위험과 명시적 대응

| 위험 | 조기 신호 | 대응 및 종료 판단 |
|---|---|---|
| 희소 감정 AP/recall 0.80 미달 | T4 baseline·T6 validation 미달 | class-balanced loss와 train-only TTS ablation까지만 수행; test 기준은 낮추지 않고 `model-not-approved` |
| 평가자 평균은 있으나 raw vote가 손상 | vote count/digest 불일치 | 해당 항목 quarantine; 평균을 역추정하지 않음 |
| 시간 라벨 부재 | T1 적격 데이터 0건 | 08-06에 timeline `deferred`; 종합 점수에 집중 |
| AI-Hub 상업 조건 불명확 | 공식 약관에서 명시 근거 없음 | 연구 전용 트랙만 허용; 상업 후보는 호환 데이터로 별도 학습 |
| 상업 후보용 실제 인간 음성 test 부재 | `commercial_evaluation_allowed=true` test 0건 | 연구 결과는 유지하되 `commercial-evaluation-blocked`; 합성 test로 대체 금지 |
| TTS가 실제 음성과 다른 shortcut 생성 | synthetic validation 상승, real validation 정체 | TTS 비율 상한 유지, real-only test, ablation에서 효용 없으면 제외 |
| 화자 누수 검증 불가 | AI-Hub 263 speaker ID 없음 | release·전사 group 분리, 화자 일반화 주장 금지 |
| p95 5초 미달 | T9 single·T10 concurrency profile 초과 | batch/window 최적화, quantization, GPU 경로 비교; 기준 완화 없이 비승인 |
| 20만원 초과 예상 | 원장 80% 또는 forecast 초과 | 탐색 중단, final 필수 run만; 100% hard stop |
| 원음 개인정보·보관 위험 | TTL/owner/consent 누락 | 서비스 입력 차단; storage gate 통과 전 외부 beta 금지 |
| Claude/Codex 버전 변동 | requested와 canonical ID 불일치 | canonical ID·날짜·transcript를 고정하고 서로 다른 버전을 같은 모델로 합산하지 않음 |

## 16. 계획 작성 교차검증 기록

- Claude Code Haiku 호출: repository-wide 탐색이 컨텍스트 한도를 초과해 `is_error=true`, `terminal_reason=blocking_limit`; 결과를 계획 근거로 사용하지 않았다. 이 실패를 계기로 9.2의 좁은 프롬프트 규칙을 추가했다.
- Claude Code Haiku 축약 호출: canonical model `claude-haiku-4-5`가 실행되고 `is_error=false`였으나 파일을 제공하지 않은 체크 문구에는 판정을 보류했다. 계획 검증 근거로 사용하지 않고 로컬 13-task/78-AC 정적 검사를 사용했다.
- Claude Code Sonnet 5 호출: `is_error=false`; soft target과 hard metric 변환의 분리, threshold infeasible 처리, train-only TTS, locked test 1회, 개인정보·계보 gate 제안을 T2·T3·T5·T7·T10·T11에 반영했다.
- Claude Code Opus 5 전체 파일 리뷰: 비용 상한에 도달해 `is_error=true`, `terminal_reason=budget_exhausted`; 결과를 사용하지 않았다.
- Claude Code Opus 5 축약 설계 리뷰: `is_error=false`, canonical model `claude-opus-5`. 고정 평가자 수, soft/hard 지표 충돌 시 선정 순서, release 간 동일 전사 누수, 상업 후보용 실제 인간 음성 test, 5분 길이별 SLO 지적을 4.1·4.2·5.2·5.3·6.1·6.2·T1·T2·T3·T6·T7·T10·T11에 반영했다.
