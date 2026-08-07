# AI-Hub 263 음원+정답지 기반 감정분류 AI 성능평가

원시 한국어 음성만 입력했을 때, 최신 오디오 LLM(Gemini)과 공개 SER 체크포인트가
AI-Hub 263 감성대화의 7감정 멀티라벨 정답지를 얼마나 재현하는지 **제로샷**으로 감사한다.
학습·fine-tuning·threshold fitting·후보 선정은 하지 않는다.

- 프로토콜: [`protocol/evaluation-plan.md`](protocol/evaluation-plan.md), [`protocol/sampling-plan.md`](protocol/sampling-plan.md), [`protocol/candidate-survey.md`](protocol/candidate-survey.md)
- 표본: `artifacts/manifests/audit-1k.jsonl` (1,000개, seed=42)
- 최종 리포트: [`reports/final-report.md`](reports/final-report.md)

## 진행 상태

| 태스크 | 상태 |
|---|---|
| T1 스캐폴딩·데이터 계약 | 완료 |
| T2 층화 audit manifest (1,000) | 완료 |
| T3 공개 SER 후보 5개 확정 | 완료 |
| T4 Gemini 오디오 트랙 | 완료 (4/5 전량, 3.1-pro-preview 181/1000 — 일일 쿼터) |
| T5 공개 SER 로컬 추론 | 완료 |
| T6 채점·지표 | 완료 |
| T7 실패 분석·최종 리포트 | 완료 |

## 실행

```bash
cd research/emotion-recognition/studies/aihub263-ser-model-audit
uv sync --group dev

# T2: 표본 재생성 (결정적 — 기존 파일과 바이트 동일해야 한다)
uv run python -m k_manner_ser_audit.build_manifest

uv run pytest -q            # 59건 (리포트 수치 출처 양방향 검증 포함)
uv run pytest -q -m network # HF/Gemini 실측 대조
```

## 원천 데이터와의 관계

`multilabel-speech-emotion-scoring` study 의 `aihub263-gold.jsonl` / `aihub263-folds.json` 을
**읽기 전용**으로 소비한다. 두 파일의 sha256 은 `audit-1k.digest.json` 에 기록되고
`tests/test_manifest.py::test_source_manifests_untouched` 가 변조를 잡는다.

원본 WAV(`datasets/raw/aihub_263_conversation_emotion/`)와 모델 가중치는 git 에 포함하지 않는다.
`usage_tier: research-restricted` — 외부 API 전송은 기존 `gemini-ser-audit` 선례에 따른다.

## 계획서 대비 실측 정정 (2026-08-07)

계획서 `.claude/plan-acc/2026-08-07-0905_aihub263-ser-model-audit.md` 를 데이터로 검증하며 확인한 사항.

| 계획서 기술 | 실측 | 대응 |
|---|---|---|
| `fold_membership` = train/val/test 3값 | fold 당 `excluded_same_transcript_ids` 1,442건이 어디에도 없음 (셋 합 42,532 ≠ 43,974) | 4-값 enum 으로 확장 |
| `hard_gold` 를 bool 로 취급 | 실제로는 `negative`/`ambiguous`/`positive` 3-값 문자열 (셋 다 truthy) | `hard_positive` bool 파생 + `hard_mask` 정합성 검증 |
| `quality_decision == exclude` 항목 제외 | gold 에 `exclude` 0건. 대상 `5fb9c92bcb503578af9edeb6` 는 gold 에 아예 없음(상류에서 제외됨) | 필터는 방어적으로 유지, 테스트로 부재를 고정 |
| 층화 축 = release × 감정 양성 여부 | 멀티라벨이라 파티션이 아님 | `release × single_label` 비례배분 + 감정별 양성 ≥20 보충 |
| 대조군 `gemini-2.5-pro` | 이 API 키에서 HTTP 404 (신규 사용자 제공 종료) | 2.5 세대 대조를 `gemini-2.5-flash` 로 대체 |
| T3 선정 기준 (a)+(c) 동시 만족 | HF 205개 후보 중 해당 모델 없음. (c) 엄격 적용 시 오픈 SER 최고 수준이 전부 탈락 | 사용자 승인 하에 하이브리드 완화, 사유를 `candidate-survey.md` 에 항목별 기록 |
| T4 "1,000 × 확정 모델 수 전량 추론" | `gemini-3.1-pro-preview` 는 일일 250건 쿼터라 하루 최대 250건 | 181건 부분 수집으로 종료하고 주 랭킹에서 분리 표기 |
| T24 "실패는 성능의 일부" | HTTP 429(크레딧 소진)·`maxOutputTokens` 설정 오류로 죽은 건은 모델 성능이 아님 | `failure_kind` 로 `api_error` / `parse_failure` 분리, 설정 오류분은 재실행 |
| 라벨 상수 재사용 | `gemini-ser-audit` 는 `angry`, gold 는 `anger` | `contract.LABELS` 단일 출처, 튜플 복사 금지 |

## 알려진 한계

원 요청의 Claude Code 4개 모델 / Codex GPT-5.6 트랙은 **오디오 입력 미지원**이라 실행할 수 없다.
ASR→텍스트 우회는 "음원+답지만" 조건을 깨므로 채택하지 않았다. 최종 리포트에 명시한다.
