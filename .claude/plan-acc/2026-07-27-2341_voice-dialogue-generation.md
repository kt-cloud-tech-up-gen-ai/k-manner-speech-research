# plan-acc: KAN-7 데이터 기반 음성 대화파일 생성

**Date:** 2026-07-27T23:41+09:00
**Archetype:** ml-research (ML Research & Pipeline)
**Confidence:** MEDIUM → 사용자 확인으로 확정
**Selection method:** 키워드 스코어링(데이터셋·벤치마크·재현성 문맥) + 사용자 Q&A

## Q&A Log

### Template-specific
- **용도:** 음성 모델 평가/학습 입력 + 사람 청취 평가용 (복수)
- **합성 엔진:** OpenAI API TTS (`gpt-4o-mini-tts`, instructions 기반 감정 연기)
- **LLM 활용:** Codex/Claude 구독으로 연기 지시문·보이스 추정 생성. 구독 limit 확인 후 **최소 30% 잔량 보존** 규칙
- **산출 단위:** 둘 다 — 발화별 938개 + 시나리오별 100개 병합 대화
- **운율:** 라벨 반영 연기 (잘못된 문장 → 라벨·error_type에 맞는 톤)
- **보이스 배정 근거:** 원본 시나리오 JSON 사용 희망 → **검증 결과 브랜치에 없음** → 합의된 대체안: CSV context 기반 LLM 추정 + 사용자 검수
- **저장:** 오디오는 repo 밖 로컬, repo에는 스크립트+매니페스트만 커밋
- **포맷:** 24kHz wav 마스터 + 16kHz mono wav 파생
- **브랜치:** `origin/KAN-7-expression-feedback-model-evaluation`에서 새 브랜치 분기
- **비용:** 사용자는 구독 사용 희망 → **TTS는 구독 과금 불가(사실 확인)**. API 크레딧 필요. 파일럿 실측 비용 보고 → 승인 게이트로 통제 (전체 추정 $1~3)

### 확정된 사실 (검증됨)
- 데이터: `research/pragmatic-appropriateness/studies/expression-feedback-model-benchmark/evaluation_dataset.csv` (KAN-7 브랜치, 938발화 + 헤더, 100 시나리오)
- 컬럼: data_id, source_file, source_index, speaker, text, context, gold_label, reference_feedback, gold_error_type, gold_error_span, reference_correction
- context에 장소/상황/화자/청자/관계/기본 말투/직전 발화 포함 → 보이스·톤 추정 근거로 사용 가능
- 원본 시나리오 JSON(`KMANNER_ORIGINAL_DIR` 등)은 repo/브랜치 어디에도 없음

## 산출 구조 (신규 study)

```
research/pragmatic-appropriateness/studies/voice-dialogue-synthesis/
├── README.md, study.yaml                  # 커밋
├── scripts/                                # 커밋
│   ├── build_voice_map.py                 # T2
│   ├── build_tone_instructions.py         # T3
│   ├── synthesize.py                      # T4/T5 (파일럿=--limit 10)
│   ├── merge_dialogues.py                 # T6
│   └── derive_and_verify.py               # T7 (16k 파생 + 검증 + 매니페스트)
├── speaker_voice_map.csv                  # 커밋 (검수 완료본)
├── tone_instructions.jsonl                # 커밋
├── manifest.csv                           # 커밋
└── (오디오: $KMANNER_AUDIO_DIR 로컬, .gitignore)
```

## Tasks (with AC)

### T0: 브랜치·환경 준비
- **Effort:** S
- **AC:**
  - Given origin/KAN-7 fetch 완료, When `git switch -c voice-dialogue-synthesis origin/KAN-7-expression-feedback-model-evaluation`, Then evaluation_dataset.csv가 워킹트리에 존재
  - Verification: `test -f .../evaluation_dataset.csv && wc -l` = 939
  - Negative: OPENAI_API_KEY 미설정 시 synthesize.py는 시작 전에 명시적 에러로 종료해야 한다
  - Termination: 브랜치 생성 + `python scripts/… --check-env` 녹색

### T1: 데이터 로더 + 구조 검증
- **Effort:** S
- **AC:**
  - Given CSV, When 로더 실행, Then 938행·100 source_file·시나리오별 화자 2명 이상 파싱, gold_label 분포 = 778/160
  - Verification: pytest 단위 테스트 (행 수·분포·화자 수 assert)
  - Negative: 필수 컬럼 누락 CSV 입력 시 ValueError
  - Termination: pytest 녹색

### T2: 화자 보이스 매핑 (LLM 추정 + 사용자 검수 게이트)
- **Effort:** M
- **AC:**
  - Given 화자별 context 샘플, When Codex(구독)로 성별·연령대 추정 후 gpt-4o-mini-tts 보이스 11종에 매핑, Then 전체 화자 100% 매핑 + 동일 시나리오 내 화자 간 보이스 중복 0건
  - Verification: 스크립트 assert (누락 0, 시나리오 내 중복 0) + **사용자 검수 승인** (speaker_voice_map.csv 제시)
  - Negative: 매핑 누락 화자가 있으면 synthesize.py가 실행 거부
  - Termination: 사용자 승인 후 CSV 커밋

### T3: 발화별 연기 지시문 생성 (구독, 30% 잔량 룰)
- **Effort:** M
- **AC:**
  - Given 발화 938개, When Codex 구독으로 배치 생성(체크포인트 JSONL, 재개 가능), Then 938건 전부 지시문 보유. 잘못된 문장은 gold_error_type 기반 톤, 잘된 문장은 관계·기본 말투 기반 톤
  - Verification: JSONL 카운트=938, 라벨별 지시문 규칙 스팟체크 20건
  - Negative: Codex rate-limit 잔량이 30% 이하로 내려가면 배치 중단 + 진행률 보고 (limit는 Codex CLI 상태 출력으로 실행 전/중 확인)
  - Termination: 938/938 완료 또는 잔량 게이트 중단 보고

### T4: TTS 파일럿 10발화 + 비용 승인 게이트
- **Effort:** S
- **AC:**
  - Given 잘된/잘못된 문장 혼합 10발화, When gpt-4o-mini-tts 합성(voice + instructions), Then 10개 24kHz wav 생성, 전부 재생 가능(duration>0, RMS 무음 아님)
  - Verification: ffprobe/soundfile 자동 검사 + 실측 API 비용 × 93.8 외삽 보고서
  - Negative: 실측 외삽 비용이 $10 초과 시 전량 합성 진행 금지(사용자 재승인 필요)
  - Termination: **사용자 승인** (품질 청취 + 비용 확인)

### T5: 전량 합성 (938 마스터)
- **Effort:** M
- **AC:**
  - Given 승인된 파일럿 설정, When 체크포인트 기반 순차 합성(재시도 3회), Then 938개 wav, 실패 0건 (실패 잔존 시 data_id 목록 보고)
  - Verification: 파일 수=938, 전수 duration>0.3s + RMS 임계 검사 스크립트
  - Negative: API 오류 지속 항목은 조용히 건너뛰지 않고 실패 목록으로 보고
  - Termination: 938/938 + 검사 스크립트 녹색

### T6: 시나리오별 대화 병합 (100)
- **Effort:** S
- **AC:**
  - Given 발화 마스터 938개, When source_file별 source_index 순 병합(턴 간 무음 600ms), Then 100개 대화 wav, 각 길이 = Σ(발화 길이)+무음 ±0.1s
  - Verification: 길이 합산 자동 검증 스크립트
  - Negative: 누락 발화가 있는 시나리오는 병합 산출 금지 + 보고
  - Termination: 100/100 + 검증 녹색

### T7: 16k 파생 + 매니페스트 + 품질 검증
- **Effort:** M
- **AC:**
  - Given 마스터 1,038개, When 16kHz mono 파생 + manifest.csv(data_id, 경로, duration, voice, instructions, sha256) 생성, Then 매니페스트 행 수 = 파일 수, checksum 전수 일치
  - Verification: 로컬 whisper STT 역전사 30발화 표본 CER < 25% (텍스트-오디오 불일치 검출)
  - Negative: CER ≥ 25% 표본 발생 시 해당 발화 재합성 대상으로 목록화
  - Termination: 매니페스트 커밋 + 검증 리포트 녹색

### T8: 문서화·커밋 (오디오 미포함 확인)
- **Effort:** S
- **AC:**
  - Given 완료 산출물, When study README/study.yaml/registry.yaml 갱신 + 커밋, Then `git status`·커밋 diff에 wav/오디오 0건
  - Verification: `git ls-files '*.wav' | wc -l` = 0, registry에 신규 study 항목 존재
  - Negative: .gitignore 없이 오디오가 스테이징되면 커밋 중단
  - Termination: 브랜치 push + PR 생성

## 제약·리스크 (명시)
- TTS는 구독 청구 불가 → **OPENAI_API_KEY 필수** (T0 게이트). 키 부재 시 대안: 로컬 오픈소스 TTS 재조사 (별도 결정)
- LLM 지시문 생성은 완전 결정적이지 않음 → tone_instructions.jsonl을 커밋해 재현성 확보 (합성 입력 고정)
- 라벨 반영 연기 품질은 자동 지표로 완전 검증 불가 → T4 파일럿 청취 + T7 표본 검증이 게이트
