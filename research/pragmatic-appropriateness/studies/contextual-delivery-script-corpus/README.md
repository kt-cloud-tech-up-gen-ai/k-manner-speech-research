# 한국어 맥락·감정 전달 대본 코퍼스

한국어 대화 음성을 합성하고 청자가 지각한 감정·전달 태도를 평가하기 위한 대본
수집 연구다. 2026-08-03 기준 공개 라이선스 원문 599개를 보존하고, 그중 자동
위험 신호가 적은 300개를 8턴 TTS 후보로 선정했다.

## 현재 결과

| 계층 | 대화 | 발화 | 상태 |
|---|---:|---:|---|
| XPersona 한국어 source | 599 | 9,362 | 대화 문구·순서와 해시·출처 보존 완료 |
| TTS 후보 | 300 | 2,400 | 연속 8턴 추출 완료, 사람 검수 대기 |
| synthetic original | 0 | 0 | 작성 양식 5개 준비, 사용자 내용 입력 대기 |
| 합성 음성 | 0 | 0 | 파일럿·비용 승인 전 생성하지 않음 |

후보 2,400발화 중 완전 동일 문장을 제외한 고유 발화는 2,300개(95.83%)이고,
한글 토큰은 5,036종이다. 이는 표면적 어휘 다양성 지표이며 관계·높임법·감정의
균형을 의미하지는 않는다.

300개 후보가 자동 구조 검사를 통과했다는 사실은 자연스러운 한국어 대본 300개가
완성됐다는 뜻이 아니다. XPersona는 PersonaChat의 다국어 확장 자료라 번역투와
반말 편향이 남아 있다. 모든 후보에 `translation_naturalness_unreviewed` 플래그와
`human_approval_required=true`를 두었다.

## 데이터 계층

- [`xpersona_ko.source.v1.jsonl`](artifacts/inputs/xpersona_ko.source.v1.jsonl):
  validation/test 599개 대화의 문구·순서를 바꾸지 않고 A/B 턴으로 구조화한 source 레코드
- [`xpersona_ko.tts_candidates.v1.jsonl`](artifacts/inputs/xpersona_ko.tts_candidates.v1.jsonl):
  split별 150개, 총 300개 8턴 후보. `raw`/`norm`/`tts_input` 세 계층은 현재 동일하다.
- [`xpersona_ko.license-ledger.v1.tsv`](artifacts/manifests/xpersona_ko.license-ledger.v1.tsv):
  후보별 출처·라이선스 체인·변경 표시·해시
- [`xpersona_ko.summary.v1.json`](artifacts/manifests/xpersona_ko.summary.v1.json):
  건수·QC 분포·산출물 SHA-256
- [`dialogue.schema.json`](schema/dialogue.schema.json): 후보 JSON 형태 계약. 해시·연속
  구간·화자·출처 관계는 `validate_corpus.py`와 함께 검사해야 한다.
- [`synthetic-original.schema.json`](schema/synthetic-original.schema.json)과
  [`synthetic_original.example.json`](templates/synthetic_original.example.json):
  사용자가 병렬 작성할 신규 대본 계약과 예시
- [`synthetic-original/`](artifacts/inputs/synthetic-original/README.md):
  `user-ko-0001.json`부터 `user-ko-0005.json`까지의 작성용 초안과 한국어 매뉴얼.
  `TODO`를 모두 교체하기 전에는 완성 대본 건수에 포함하지 않는다.
- [`claude-opus-sample-audit.md`](reports/claude-opus-sample-audit.md):
  이전 후보 스냅샷 30개의 자연스러움·민감성 보조 감사와 사람 검수 우선순위

원문 수집본은 `collected_translated_open_license`, 사용자나 모델이 외부 문장을
복사하지 않고 만든 대본은 `synthetic_original`로 기록한다. 두 트랙의 ID, 라이선스,
품질 주장과 데이터 분할은 합치지 않는다.

## 라이선스 원칙

XPersona 저장소의 MIT 고지와 상위 PersonaChat의 CC BY 4.0 고지를 보수적으로
함께 유지한다. 후보 대본은 원 대화의 연속 8턴을 추출했으며 문장은 자동 수정하지
않았다. 세부 고지는 [`NOTICE.md`](NOTICE.md)와
[`datasets/xpersona/README.md`](../../../../datasets/xpersona/README.md)에 있다.
XPersona 파생 레코드를 재배포할 때는 보존한
[`XPERSONA-MIT.txt`](licenses/XPERSONA-MIT.txt)를 함께 포함한다.

인터넷에 공개돼 있다는 이유만으로 영화·드라마·OTT 자막, 커뮤니티 글, 라이선스가
없는 대본을 포함하지 않는다. 이 연구의 라이선스 기록은 법률 자문이 아니므로
상업 배포 전 최종 용도에 맞춘 권리 검토가 필요하다.

## 재현

Python 3.12 이상과 표준 라이브러리만 사용한다.

```bash
curl -sS https://raw.githubusercontent.com/HLTCHKUST/Xpersona/1da049a1bbf3b01548f98cc23ba75ef871416e50/dataset/Ko_persona_split_test_human_annotated.json -o /tmp/xpersona-ko-test.json
curl -sS https://raw.githubusercontent.com/HLTCHKUST/Xpersona/1da049a1bbf3b01548f98cc23ba75ef871416e50/dataset/Ko_persona_split_valid_human_annotated.json -o /tmp/xpersona-ko-valid.json

python scripts/build_xpersona_corpus.py \
  --test-source /tmp/xpersona-ko-test.json \
  --valid-source /tmp/xpersona-ko-valid.json \
  --retrieved-at 2026-08-03

python scripts/validate_corpus.py --require-production-contract
python -m unittest discover -s tests -v
```

빌더와 production validator는 XPersona 커밋 `1da049a1…`, PersonaChat 라이선스
커밋 `a29567f7…`, 아래 두 원본 해시를 모두 고정한다. `--require-tts-ready`는 별도의
사람 승인·모델·voice·프롬프트 계약이며 현재 검수 대기 후보에는 의도적으로 실패한다.

재생성 시 원본 SHA-256은 summary의 다음 값과 같아야 한다.

- test: `f7ac6bd2aec7014a28d34bb34dceed653b389ce25d21ca770e77142578dc70a6`
- validation: `188470f863f639946bc8248a9f6aa1e589b41ec61792b88b81e7a95c72deeae0`

## 다음 게이트

1. 사람이 300개 후보의 번역투·맥락 단절·실존 브랜드·민감 내용을 검토한다.
2. 승인본에서 관계·높임법·화행·의도 감정을 주석한다.
3. 대표 24~40건으로 Gemini 3.1 Flash TTS Preview와 GA 2.5 Flash TTS를 비교한다.
4. 비용과 청취 품질 승인 후에만 300건 전량을 생성한다.
5. 평가자에게 의도 감정·모델·voice·프롬프트를 숨긴 채
   [`emotion-rubric-v1.md`](protocol/emotion-rubric-v1.md)로 평가한다.

전체 실행 순서와 병렬 작업 경계는
[`collection-and-tts-plan.md`](protocol/collection-and-tts-plan.md)에 있다.
