# plan-acc: AI-Hub 263 음원+정답지 기반 감정분류 AI 성능평가

**Date:** 2026-08-07T09:05+09:00
**Archetype:** ML Research & Pipeline (`ml-research`)
**Confidence:** HIGH (키워드 매칭: 모델/벤치마크/데이터셋/평가/추론 다수)
**Selection method:** 키워드 스코어링 자동 선택
**Phase 0:** skip — 모든 신호 경로(`datasets/raw/aihub_263_conversation_emotion/`)가 cwd git root 내부

---

## 배경 사실 (조사로 확인, 가정 아님)

| 항목 | 확인 내용 | 근거 |
|---|---|---|
| 음원 | `release_4` / `release_5` / `release_5_2` WAV, 총 43,974 항목 | 디렉터리 열거 + gold 라인 수 |
| 정답지 | `research/emotion-recognition/studies/multilabel-speech-emotion-scoring/artifacts/manifests/aihub263-gold.jsonl` — 7감정 `vote_counts`/`hard_gold`/`hard_mask`/`human_mean`/`quality_decision`/`wav_path`/`audio_sha256` | 파일 직접 확인 |
| 품질 정책 | `_quality_review/exclude`(1건), `low_quality_sample`, `review` 디렉터리 존재. gold에 `quality_decision` 필드 | 디렉터리 + gold 확인 |
| 기존 평가 프로토콜 | macro-F2 / class-macro Brier / macro-mAP 주지표, accuracy·exact-match 주지표 배제, candidate freeze 후 test 1회 | `protocol/evaluation-plan.md` |
| 기존 오디오→LLM 패턴 | `studies/gemini-ser-audit/run_audit.py` — WAV base64 직접 전송, 전사·파일명·정답 미전송, 7라벨 집합만 제공 | 파일 직접 확인 |
| 모델 접근성 | **Claude 모델군은 오디오 입력 미지원**(image/PDF/document/text만). Codex 기본 모델 `gpt-5.6-sol` 확인되나 CLI 에이전트로 WAV 감정분류 입력 경로 없음 | claude-api skill 문서 + `codex --help` + `~/.codex/config.toml` |
| 라이선스 | gold `usage_tier: research-restricted`. 기존 Gemini 감사에서 외부 API 전송 선례 존재 | gold 필드 + run_audit.py |

---

## Q&A Log

### A. 모델 & 추론
1. **작업 종류** — 평가만(evaluation). 학습·fine-tuning 없음.
2. **모델 호출 방식** — LLM 트랙: Gemini API(오디오 직접 입력). 공개 SER 트랙: Hugging Face 체크포인트 로컬 추론.
3. **LLM 트랙 원 요청 대비 변경 (사용자 승인)** — "Claude Code 최신 4개 + Codex GPT5.6 sol/terra/luna"는 **오디오 입력 미지원으로 실행 불가**. 사용자 결정: **오디오 지원 모델(Gemini 최신 계열)로 대체**, ASR→텍스트 우회는 채택하지 않음("음원+답지만" 조건 유지).
4. **Gemini 범위** — 최신 3.5 계열 중심 + `gemini-2.5-pro` 세대 대조. 실제 사용 가능 모델은 런타임 조회로 확정.
5. **공개 모델 선정/추론** — 제로샷 추론만, 학습 없음. 병렬 조사로 후보 수집 후 5개로 축소.
6. **입력** — 원시 WAV(전사·파일명·정답·화자속성 미전송). 규모: 층화 1,000개.
7. **출력** — 7감정 각각의 확률/점수 + 판정. 구조화 JSON.

### B. 데이터셋 & 라벨링
8. **출처** — AI-Hub 263 감성대화(자체 다운로드 원본, git 미포함).
9. **라이선스** — `research-restricted`. 외부 API 전송은 기존 Gemini 감사 선례에 따라 **허용**(사용자 확인).
10. **버전 관리** — 원본 WAV는 git 미포함. 신규 산출물은 manifest(JSONL) + checksums만 커밋.
11. **라벨 정의 (사용자 결정: 둘 다)**
    - **주지표**: 기존 멀티라벨 프로토콜 — `hard_gold`/`hard_mask` 기반 7감정 독립 판정.
    - **부지표**: `vote_counts` 최빈값 파생 단일라벨 7-class.
12. **split (조사로 정정)** — `aihub263-folds.json`은 **leave-one-release-out 3-fold**이며 3개 fold `test_ids`의 합집합이 43,974(전체)다. 따라서 "frozen test 항목을 제외"하는 것은 **구현 불가**이며, 대신 다음으로 대체한다:
    - 층화 표본 1,000개로 별도 audit manifest 생성, 각 항목에 **fold별 membership(train/val/test)을 기록**한다.
    - 본 감사는 **학습·threshold fitting·candidate selection을 일절 수행하지 않는 제로샷 감사**이므로 기존 study의 freeze 원칙을 소비하지 않는다. 이 사실과 "본 감사 결과를 multilabel study의 후보 재선정에 사용하지 않는다"를 `protocol/`에 명시한다.
    - 기존 gold/folds는 **읽기 전용**.

### C. 평가 & 벤치마크
13. **지표**
    - 주: class-macro Brier, macro-F2, macro-mAP (1표 ambiguous 셀은 AP·F2에서 mask, Brier는 전 유효 soft target 사용)
    - 부: 단일라벨 accuracy, macro-F1
14. **베이스라인** — (a) train prevalence 예측 (b) 기존 study의 `validation-baselines.json` 수치 참조. 목표는 "prevalence 베이스라인 초과"를 최소 통과선으로 하고, 절대 목표치는 사전 설정하지 않음(탐색적 감사).
15. **벤치마크셋** — 본 audit manifest(층화 1,000). 공개 벤치마크 아님.
16. **실패 케이스** — false positive / false negative / 라벨공간 불일치 / 응답 파싱 실패 4범주로 분류, 최소 3건 정성 분석.

### D. 인프라 & 재현성
17. **하드웨어** — 로컬 Apple Silicon(MPS/CPU). 비용 상한 없음(단, cost-ledger에 누적 기록).
18. **실험 추적** — 수동 JSON 로그(`artifacts/results/`) + cost-ledger. 기존 study 관례 준수.
19. **설정 관리** — `configs/default.yaml` + argparse (기존 study 패턴).
20. **재현성** — seed 고정, `uv.lock` 커밋, 실행 커맨드를 README에 기재.
21. **아티팩트** — 모델 가중치·원본 WAV는 git 미포함. manifest/results JSONL만 커밋.

### E. 운영
22. **latency 목표** — 없음(배치 평가). 단 모델별 초당 처리량은 기록.
23. **배포** — 없음. CLI 스크립트 + 리포트.
24. **실패 추론 처리** — 파싱 실패/refusal은 별도 카운트, 지표 산출에서 제외하지 않고 `parse_failure` 범주로 명시 보고(성능의 일부).

### 산출물 위치
- **신규 study**: `research/emotion-recognition/studies/aihub263-ser-model-audit/`

---

## Tasks (with AC)

### T1: study 스캐폴딩 및 데이터 계약 고정
- **Effort:** S
- **내용:** `studies/aihub263-ser-model-audit/` 생성 — `study.yaml`, `README.md`, `configs/default.yaml`, `src/`, `artifacts/{manifests,results}`, `protocol/`, `pyproject.toml`. `research/registry.yaml`에 study 등록.
- **AC:**
  - Given 신규 디렉터리, When `study.yaml`을 로드, Then `id: aihub263-ser-model-audit`, `datasets: [AIHub_Conversation_Emotion_263]`, `status: active`가 존재한다.
  - Verification: `python -c "import yaml,sys; d=yaml.safe_load(open('study.yaml')); assert d['id']=='aihub263-ser-model-audit'"` 및 registry.yaml 파싱 통과.
  - Negative: 기존 `multilabel-speech-emotion-scoring/artifacts/` 하위 파일이 1바이트라도 변경되면 실패 — `git diff --stat -- research/emotion-recognition/studies/multilabel-speech-emotion-scoring/` 이 빈 출력이어야 한다.
  - Termination: 디렉터리 생성 + registry 등록 커밋 완료.

### T2: 층화 audit manifest 생성 (1,000개)
- **Effort:** M
- **내용:** `aihub263-gold.jsonl`에서 층화 표본 추출 → `artifacts/manifests/audit-1k.jsonl`. 층화 축: release(4/5/5_2) × 각 감정 양성 여부. `quality_decision`이 exclude인 항목 제외, `low_quality`는 플래그 유지하되 포함(별도 서브집계). 각 항목에 fold별 membership 기록. `single_label` 동점 시 tie-break는 **gold 전체 prevalence 내림차순** 고정.
- **AC:**
  - Given gold JSONL과 folds JSON, When seed=42로 샘플러 실행, Then 정확히 1,000개 항목이 출력되고 각 항목은 `item_id`, `wav_path`, `audio_sha256`, `hard_gold`, `hard_mask`, `vote_counts`, `single_label`, `single_label_tied`(bool), `release`, `quality_decision`, `fold_membership`(3-fold 각각의 train/val/test)을 갖는다.
  - Verification: `pytest tests/test_manifest.py` — (a) 항목 수 1,000 (b) 7감정 각각 양성(vote≥2) 항목 ≥ 20 (c) 동일 seed 2회 실행 시 digest 동일 (d) 모든 항목의 `fold_membership`이 3개 fold 전부에 대해 채워짐.
  - Negative: `_quality_review/exclude`에 있는 `5fb9c92bcb503578af9edeb6`가 manifest에 포함되면 테스트 실패. tie 발생 시 `single_label_tied`가 false로 기록되면 실패.
  - Termination: `audit-1k.jsonl` + `audit-1k.digest.json` 커밋.

### T3: 공개 SER 모델 병렬 조사 → 후보 5개 확정
- **Effort:** M
- **내용:** 최신 공개 SER 모델을 병렬 조사(HF Hub, 최근 논문). 선정 기준 4개를 모두 만족: (a) 한국어 또는 다국어 음성 지원 (b) 7감정 라벨 매핑 가능 (c) 최근 12개월 내 공개/갱신 (d) 상업/연구 이용 허용 라이선스. 후보표를 `protocol/candidate-survey.md`에 기록하고 5개 선정.
- **AC:**
  - Given 조사 결과, When `candidate-survey.md`를 검토, Then 최소 10개 후보가 4개 기준별 판정과 출처 URL과 함께 표로 기록되고, 그중 5개가 `selected: true`로 표시된다.
  - Verification: 선정된 5개 각각에 대해 `huggingface_hub.model_info(repo_id)` 호출이 성공하고 라이선스 필드가 조회된다.
  - Negative: 라이선스가 불명(`null`)이거나 non-commercial 제한이 있는 모델이 selected에 포함되면 실패.
  - Termination: `candidate-survey.md` 커밋 + 선정 5개 repo_id가 `configs/default.yaml`에 기재.

### T4: Gemini 오디오 트랙 실행기
- **Effort:** M
- **내용:** `src/run_gemini_track.py`. `gemini-ser-audit/run_audit.py`의 전송 정책(원시 WAV + 라벨 집합만, 전사·정답·파일명 미전송)을 계승. 런타임에 사용 가능 모델을 조회해 최신 3.5 계열 + `gemini-2.5-pro`를 확정. 출력은 7감정 점수 JSON. 응답은 원본 그대로 `artifacts/results/raw/<model>/<item_id>.json`에 저장.
- **AC:**
  - Given `GEMINI_API_KEY` 설정과 audit manifest, When 5개 항목으로 smoke run, Then 각 모델별로 7개 감정 키를 모두 가진 파싱된 점수 객체가 생성된다.
  - Verification: `pytest tests/test_gemini_payload.py` — 요청 payload에 `normalized_source_text`, `hard_gold`, `hard_mask`, `vote_counts`, `human_mean`, `single_label`, `item_id`, `wav_path`, `release` 문자열이 **포함되지 않음**을 assert. 동일 assert를 T5 공개모델 트랙 입력에도 적용.
  - Negative: 프롬프트나 payload에 정답 라벨이 유출되면 테스트 실패.
  - Termination: 1,000개 × 확정 모델 수 전량 추론 완료, `cost-ledger.json` 갱신.

### T5: 공개 SER 모델 로컬 추론 실행기
- **Effort:** L
- **내용:** `src/run_openmodel_track.py`. 5개 모델을 로컬(MPS/CPU) 제로샷 추론. 각 모델의 네이티브 라벨 공간 → 7감정 매핑 테이블을 `protocol/label-mapping.md`에 명시(매핑 불가 라벨은 `unmapped`로 기록). 모델별 처리량(초/샘플) 기록.
- **AC:**
  - Given 선정 5개 모델, When 20개 샘플 smoke run, Then 각 모델이 7감정 점수 벡터를 반환하고 라벨 매핑 커버리지가 리포트된다.
  - Verification: `pytest tests/test_label_mapping.py` — 매핑 테이블의 모든 소스 라벨이 7감정 중 하나 또는 `unmapped`로 명시적으로 대응되며, 누락된 소스 라벨이 0개.
  - Negative: 매핑 테이블에 없는 라벨이 런타임에 등장하면 예외 발생(무언의 drop 금지).
  - Termination: 1,000개 × 5모델 전량 추론 완료, throughput JSON 기록.

### T6: 채점 및 지표 산출
- **Effort:** M
- **내용:** `src/score.py`. 주지표(class-macro Brier, macro-F2, macro-mAP; 1표 ambiguous 셀 mask) + 부지표(단일라벨 accuracy, macro-F1) + prevalence 베이스라인. `parse_failure` 카운트 별도 보고. release별·quality_decision별 서브집계.
- **AC:**
  - Given 모든 모델 추론 결과, When `score.py` 실행, Then `artifacts/results/metrics.json`에 모델별 주지표 3종 + 부지표 2종 + parse_failure율 + prevalence 베이스라인이 기록된다.
  - Verification: `pytest tests/test_scoring.py` — 합성 fixture(완전정답/완전오답/prevalence 예측)에 대해 Brier=0 / Brier=1 / 베이스라인 일치가 각각 성립.
  - Negative: `hard_mask`가 false인 셀이 F2·mAP 계산에 포함되면 테스트 실패.
  - Termination: `metrics.json` 커밋.

### T7: 실패 케이스 분석 및 최종 리포트
- **Effort:** M
- **내용:** `reports/final-report.md`. 모델 랭킹, 주지표/부지표 표, 실패 케이스 4범주별 최소 3건 정성 분석, LLM 트랙 대체(Claude/Codex 오디오 미지원)에 대한 명시적 한계 기술, 비용 실측치.
- **AC:**
  - Given metrics.json과 raw 응답, When 리포트를 검토, Then (a) 모델별 주지표 표 (b) 실패 케이스 ≥3건 with item_id·기대·실제 (c) "원 요청의 Claude/Codex 트랙을 오디오 미지원으로 대체함" 문단 (d) 실측 API 비용이 모두 존재한다.
  - Verification: 수동 체크리스트 4항목 전부 충족 + 리포트 내 모든 수치가 `metrics.json`/`cost-ledger.json`에서 grep으로 대조 가능.
  - Negative: 근거 파일에 없는 수치가 리포트에 등장하면 실패(추정치 기재 금지).
  - Termination: `reports/final-report.md` 커밋 + `study.yaml` status 갱신.

---

## 명시적 제외 사항 (scope guard)

- 학습·fine-tuning 없음 (T3~T5 전부 제로샷).
- 기존 `multilabel-speech-emotion-scoring`의 gold/folds/CSV는 **읽기 전용** — 수정 금지.
- folds는 leave-one-release-out이라 test 항목 제외가 불가능하다. 본 감사는 학습·threshold fitting·candidate selection을 하지 않는 제로샷 감사이므로 freeze를 소비하지 않으며, 본 감사 결과를 multilabel study의 후보 재선정에 사용하지 않는다.
- `gemini-ser-audit/run_audit.py`는 산출물이 없고 샘플러가 TSV 단일라벨 균형추출이라 코드 재사용 대상이 아니다. 전송 정책(원시 WAV만, 정답·전사 미전송), 16-bit PCM 검증, SER 전용 프롬프트만 계승한다.
- ASR→텍스트 감정분류 트랙 미포함(사용자 결정).
- Claude/Codex 모델 트랙 미포함 — 오디오 입력 미지원이라는 기술적 제약 때문이며, 리포트에 명시한다.
