# 층화 표본 추출 계획 (audit-1k)

본 문서는 `src/k_manner_ser_audit/build_manifest.py` 가 구현하는 알고리즘을 사전에 고정한다.
AC 는 결과만 제약하므로, 방법은 코드보다 먼저 여기에 명시한다.

## 모집단

- 원천: `../multilabel-speech-emotion-scoring/artifacts/manifests/aihub263-gold.jsonl` (읽기 전용, 43,974행)
- `quality_decision` 분포: `keep` 28,903 / `low_quality` 15,069 / `review` 2 / **`exclude` 0**
- 계획서가 지정한 제외 대상 `5fb9c92bcb503578af9edeb6` 는 gold 에 존재하지 않는다
  (`_quality_review/exclude/` 에만 WAV 가 있고 gold 생성 단계에서 이미 제외됨).
  따라서 본 샘플러는 `quality_decision == "exclude"` 필터를 **방어적으로 유지**하되 실제 제거량은 0이다.
- `low_quality` 는 포함하되 `quality_decision` 필드를 보존해 채점 시 서브집계한다.
  `review` 2건도 동일하게 포함·플래그한다.

## 층화 축 — 왜 "release × 감정 양성 여부" 가 아닌가

항목은 멀티라벨이라 한 항목이 여러 감정의 양성 버킷에 동시에 속한다.
그러면 층(stratum) 배정이 유일하지 않아 비례 배분이 정의되지 않는다.
대신 **진짜 파티션**인 `release × single_label` 을 층으로 쓰고,
멀티라벨 커버리지(감정별 양성 ≥ 20)는 별도의 결정적 보충(top-up) 단계로 보장한다.

- `release`: `release_4`(14,590) / `release_5`(10,011) / `release_5_2`(19,373)
- `single_label`: `vote_counts` 의 argmax. 동점이면 **gold 전체 prevalence 내림차순**으로 결정하고
  `single_label_tied: true` 를 기록한다.
- gold 전체 양성(vote ≥ 2) prevalence: sadness 20,592 / neutral 10,642 / anger 9,385 /
  happiness 4,865 / fear 3,503 / disgust 3,476 / surprise 1,512

## 알고리즘 (seed=42, 결정적)

1. **정렬 키 고정** — 각 항목에 `sha256(f"{seed}:{item_id}")` 를 부여하고 층 내부를 이 값으로 오름차순 정렬한다.
   입력 파일의 행 순서에 의존하지 않는다.
2. **비례 배분** — 층별 목표치 = `1000 * |층| / 43974`. 정수부를 먼저 배정하고,
   남은 자리는 **최대 잔여법**(잔여 내림차순, 동률이면 층 키 오름차순)으로 채운다.
   층 크기보다 큰 배정은 층 크기로 잘라내고, 잘린 몫은 같은 규칙으로 재분배한다.
3. **1차 선택** — 각 층에서 정렬 순서대로 배정 수만큼 취한다. 합계 = 1,000.
4. **보충(top-up)** — 감정 `e` 의 양성(vote ≥ 2) 표본 수가 20 미만이면 부족분만큼 반복한다:
   - 후보: 미선택 항목 중 `e` 양성인 것, 정렬 키 오름차순 첫 번째.
   - 방출: 현재 선택된 항목 중 (a) 어떤 감정도 20 미만으로 떨어뜨리지 않고
     (b) 소속 층이 배정 대비 가장 과대한 것, 동률이면 정렬 키 **내림차순** 첫 번째.
   - 방출 후보가 없으면 예외를 던진다(조용한 실패 금지).
   - 감정 처리 순서는 prevalence **오름차순**(희소 감정 우선).
5. **출력 정렬** — 최종 1,000행을 `item_id` 오름차순으로 기록해 파일 바이트가 재현되게 한다.

관측 prevalence 상 최소 감정 surprise 도 3.4%(≈34/1,000 기대)라 4단계는 대개 무동작이지만,
보장을 코드로 강제한다.

## 출력 스키마 — `artifacts/manifests/audit-1k.jsonl`

항목당 필드:

| 필드 | 설명 |
|---|---|
| `item_id` | gold 원본 id |
| `wav_path` | `datasets/raw/aihub_263_conversation_emotion/` 기준 상대 경로 |
| `audio_sha256` | gold 값 그대로 (오디오 무결성 검증용) |
| `duration_sec` | gold 값 |
| `release` | `release_4` / `release_5` / `release_5_2` |
| `quality_decision` | `keep` / `low_quality` / `review` |
| `vote_counts` | 7감정 정수 |
| `hard_gold` | 7감정 3-값 문자열 `negative`/`ambiguous`/`positive` (gold 원본 그대로) |
| `hard_positive` | 7감정 **bool** — `hard_gold == "positive"` 를 파싱한 값 |
| `hard_mask` | 7감정 bool, gold 값 |
| `human_mean` | 7감정 실수, gold 값 |
| `valid_raters` | gold 값 |
| `single_label` | 파생 최빈 감정 |
| `single_label_tied` | bool |
| `fold_membership` | 길이 3 리스트, 각 원소 ∈ {`train`,`validation`,`test`,`excluded_same_transcript`} |

`normalized_source_text` 는 **의도적으로 제외**한다. 모델 입력 경로에 전사가 실려 나가는 사고를 원천 차단한다.

### fold_membership 이 4-값인 이유

`aihub263-folds.json` 의 각 fold 는
`train_ids` + `validation_ids` + `test_ids` + `excluded_same_transcript_ids` = 43,974 (중복 0)이다.
즉 fold 당 1,442건(3.3%)은 train/val/test 어디에도 속하지 않는다.
3-값 enum 으로 조회하면 이 항목들이 `null` 로 조용히 기록되므로, 네 번째 값을 명시한다.

### hard_gold 가 3-값인 이유

gold 의 `hard_gold` 는 bool 이 아니라 `negative`(0표) / `ambiguous`(1표) / `positive`(2표 이상)이며,
`hard_mask == (hard_gold != "ambiguous")` 이다 (gold 전체 분포: negative 217,137 / ambiguous 36,706 / positive 53,975).
세 값 모두 truthy 인 문자열이라 `if hard_gold[e]:` 는 항상 참이 된다.
로더가 `hard_positive` bool 을 파생하고 `hard_mask` 와의 정합성을 검증하므로
downstream 코드는 문자열을 조건식에 쓰지 않는다.

## 사이드카 — `audit-1k.digest.json`

`sha256` (JSONL 바이트), 항목 수, seed, 소스 gold/folds 의 sha256, 층별 배정표,
감정별 양성 수, release/quality 분포를 기록한다. 동일 seed 재실행 시 digest 가 일치해야 한다.
