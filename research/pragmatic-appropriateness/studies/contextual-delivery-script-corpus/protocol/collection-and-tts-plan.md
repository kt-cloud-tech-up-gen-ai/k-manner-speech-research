# 대본 수집 → Gemini TTS → 감정 평가 실행 계획

기준일: 2026-08-03

## 목표와 완료 정의

이 작업의 완료 단위는 “인터넷에서 300줄을 복사함”이 아니라 다음 네 계약을 모두
만족하는 300개 대화다.

1. 출처·저자/프로젝트·라이선스·변경 내역·해시가 대본별로 추적된다.
2. 2화자, 4~10턴의 TTS 입력과 원문이 서로 다른 계층으로 보존된다.
3. 의도한 감정, 합성 조건, 청자가 지각한 감정이 서로 다른 필드다.
4. 비용 승인과 짧은 파일럿 청취 전에는 전량 합성하지 않는다.

## 현재 병렬 작업 경계

| 작업선 | 담당 | 산출물 | 합류 조건 |
|---|---|---|---|
| 공개 원문 수집 | 이 study | XPersona source 599개, TTS 후보 300개, 라이선스 원장 | 사람 문장 승인 |
| 신규 대본 작성 | 사용자 | `synthetic_original` 대본 | 동일 schema로 변환, 외부 문장 미복사 선언 |
| 기존 음원 조사 | 다른 세션 | 공개/제한 음원 후보와 권리 조건 | 이 study의 합성 음성과 별도 provenance 유지 |
| TTS 실행 | 후속 실행 | 요청 manifest, WAV, 응답/비용 로그 | 파일럿 품질·비용 승인 |
| 청취 평가 | 사용자+평가자 | 익명 원평정, 집계, 신뢰도 | 평가자 3명/샘플, 루브릭 게이트 통과 |

기존 미커밋 `voice-dialogue-synthesis/` 구현은 다른 데이터 100개 시나리오·938발화에
결합돼 있으므로 이번 입력에 그대로 연결하지 않는다. 모델·voice·tone mapping은 이
코퍼스의 안정적인 `script_id`로 새로 생성한다.

## 단계와 게이트

### P0. 권리 근거가 있는 후보 수집 — 완료

- XPersona 한국어 test 300개·validation 299개의 대화 문구·순서를 바꾸지 않고
  A/B 턴 구조와 provenance를 덧붙여 보존한다.
- XPersona MIT 고지와 upstream PersonaChat CC BY 4.0 고지를 함께 기록한다.
- 영화·드라마·OTT 자막, 인터넷 커뮤니티 복사본, 재배포가 금지되거나 불명확한
  원문은 제외한다.
- 원문 599개와 후보 300개의 파일·레코드·문장 SHA-256을 고정한다.

완료 게이트: `validate_corpus.py --require-production-contract` 성공.

### P1. 사람 대본 검수 — 다음 작업

300개 후보를 두 명이 나눠 읽고 다음 중 하나로 판정한다.

- `approve_raw`: 그대로 사용 가능
- `approve_after_norm`: 뜻을 바꾸지 않는 띄어쓰기·명백한 번역 오류 수정
- `rewrite_as_derived`: 실질적 재작성. CC BY 파생 표시와 before/after 로그 필수
- `exclude`: 맥락 단절, 민감/유해 내용, 실존 인물·브랜드 위험, TTS 부적합

한 후보가 탈락하면 아직 선택하지 않은 299개 source 후보에서 같은 절차로 대체한다.
정규화는 `raw`를 바꾸지 않고 `norm.operations[]`에 span·before·after·reviewer를
남긴다. TTS 발음용 숫자·단위·외래어 표기만 바꿀 때는 `tts_input.operations[]`에
별도로 기록한다.

완료 게이트:

- 승인된 300개 모두 2화자·4~10턴
- `raw` 해시 불변
- 빈 `norm`/`tts_input` 변환 로그 없음 또는 변경 내역 완비
- 실존 개인정보·위험 콘텐츠 0건

### P2. 맥락·의도 감정 설계

원문은 감정 정답을 제공하지 않는다. 승인된 대본에 다음을 새로 주석한다.

- 상황, 장소, 채널, 소음, 공개성, 긴급성
- 관계, 권력차, 친밀도, 기대 높임법
- 화행: 인사, 요청, 거절, 정정, 사과, 위로, 축하, 불만, 경고 등
- `intended_emotion`: `neutral`, `joy`, `sadness`, `anger_frustration`,
  `anxiety_fear`, `surprise`, `warmth_playfulness`, `mixed` 중 하나
- 의도 강도 1~5와 예상 valence/arousal/dominance 범위
- 허용·필수·피해야 할 전달 태도

XPersona의 반말·잡담 편향은 사용자 `synthetic_original` 트랙에서 직장, 고객응대,
학교, 세대차, 초면, 하십시오체·해요체로 보충한다. collected와 synthetic의 분포를
따로 보고한 뒤 최종 실험에서 층화한다.

완료 게이트: 감정·관계·높임법 어느 한 범주도 전체의 35%를 넘지 않거나, 넘는
이유와 보정 샘플 계획이 문서화됨.

### P3. Gemini TTS 파일럿 24~40건

기본 경로는 입력 텍스트·오디오를 고객 로그로 남기지 않는다고 명시한
[Google Cloud Text-to-Speech](https://docs.cloud.google.com/text-to-speech/docs/data-logging)다.

비교 조건:

| 조건 | 모델 | 상태 | 목적 |
|---|---|---|---|
| A | `gemini-3.1-flash-tts-preview` | Preview | 감정·스타일 표현력 |
| B | `gemini-2.5-flash-tts` | GA | 안정성·비용 기준선 |

[Cloud Gemini-TTS 문서](https://docs.cloud.google.com/text-to-speech/docs/gemini-tts)에
따라 `ko-KR`, 2화자, `LINEAR16`, 24 kHz mono를 사용한다. 3.1 Preview는 입력
8,192토큰, 출력 16,384토큰을 지원하지만 Cloud freeform 입력의 더 엄격한 제한인
대화 4,000바이트 이하, prompt+대화 8,000바이트 이하를 실행 게이트로 삼는다.

파일럿은 감정 7종, 강도, 말높임, 대화 길이, 두 화자 조합을 층화한다. 동일 대본을
두 모델로 만들되 voice 순서를 교차 배치한다. 평가자는 모델·voice·의도 감정을
모른다.

완료 게이트는 모델별로 독립 적용한다. 1~5 수치 축은 3인 평정의 턴별·파일별
중앙값을 먼저 만들고, 감정 범주 포함률은 평가자별 원평정을 사용한다. 다음 기준을
모두 만족한 모델만 전량 합성 후보가 된다.

- 24~40건의 최종 기술 성공률 95% 이상
- 잘림·무음·클리핑·화자 뒤바뀜 같은 미해결 치명 오류 0건. 원인이 분리된 실패도
  수정·재생성한 파일이 나머지 게이트를 통과해야 하며 실패 파일을 분모에서 빼지 않음
- 파일 단위 운율·발화 자연스러움과 명료도의 중앙값이 각각 4 이상이고, 어느 축도
  파일의 10%를 초과해 중앙값 3 미만이 되지 않음
- 단일 의도 감정 7종을 사용한 턴에서, 의도 범주가 평가자의 주 또는 보조 지각 범주에
  포함된 원평정 비율 70% 이상. `mixed` 턴은 이 파일럿 비교에서 제외
- 턴 단위 관계·상황 적절성 중앙값이 각각 4 이상이고, 어느 축도 턴의 10%를 초과해
  중앙값 3 미만이 되지 않음
- 실측 분당 비용으로 300건 예상 비용을 산출하고 사용자가 승인

두 모델이 모두 통과하면 감정 범주 포함률, 운율 자연스러움 중앙값, 기술 성공률,
예상 총비용 순으로 비교한다. 어느 모델도 통과하지 못하면 prompt·voice·대본 또는
루브릭을 수정해 새 파일럿으로 되돌아가며 P4로 진행하지 않는다.

### P4. 전량 합성

P4 진입 전에는 위 P3 기준을 통과한 모델 하나와 정확한 API 경로, model ID,
`prompt_version`, voice map, 예상 총비용을 고정하고 사용자 승인을 기록한다. 이 결정
레코드가 없거나 P3 기준 중 하나라도 미달이면 전량 합성을 시작하지 않는다.

비용을 우선하면 [Gemini Batch API](https://ai.google.dev/gemini-api/docs/batch-api)를
사용할 수 있다. Batch는 `generateContent`에서만 제공되고 표준 비용의 50%이며
비긴급 작업의 목표 완료 시간은 24시간이다.

Cloud TTS와 Gemini Developer API Batch는 서로 다른 처리 경로다. Cloud TTS의
“고객 text/audio를 로깅하지 않음” 문구를 Developer API에 확대 적용하지 않는다.
Batch로 전환할 때는 별도 사용자 승인 아래 유료 Developer API만 사용하고,
[Gemini API 약관](https://ai.google.dev/gemini-api/terms), 데이터 사용 설정, 지원 모델을
다시 확인한다. Cloud의 GA `gemini-2.5-flash-tts`와 Developer API의 모델 ID를 같은
문자열로 가정하지 않으며 `api_path`, 정확한 model ID, billing project를 별도 실험
조건으로 기록한다. 비용 때문에 실행 중 자동 전환하지 않는다.

[2026-08-03 가격표](https://ai.google.dev/gemini-api/docs/pricing)의 3.1 Flash TTS는
오디오 출력 1백만 토큰당 표준 $20, Batch $10이고 오디오는 초당 25토큰이다.
300개×30초(150분)라면 출력비만 약 $4.50 또는 Batch $2.25다. 입력·재시도·여분
take 비용은 별도다. 가격은 실행 직전에 다시 고정한다.

25~50개 요청 단위로 6~12개 작업을 만들고 다음 키를 안정적으로 저장한다.

```text
request_key = sha256(script_id | prompt_version | model | voice_map | take_index)
```

원본 출력은 덮어쓰지 않는다. 스타일이 약해 다시 만든 음성은 기술 재시도가 아니라
새 `take_index`다.

### P5. 자동 음성 QC

각 WAV에 다음을 기록한다.

- model ID, API 경로, SDK 버전, region, request/batch ID
- 전체 prompt, voice map, take, 응답 상태, 토큰, 비용, 지연시간
- 파일 경로·SHA-256, codec, sample rate, channels, bit depth, duration
- 무음 비율, peak/clipping, 잘림 여부, 화자 순서·음색 일관성
- ASR 전사와 `norm.text`의 CER. 숫자·외래어의 허용 발음은 별도 정규화
- forced alignment나 전사 정렬로 얻은 턴별 시작·끝 시각. 감정 평정 플레이어는
  이 경계를 사용하고, 경계 신뢰도가 낮으면 턴 평가를 보류

실패 처리:

- 408/429/5xx: `Retry-After` 우선, full-jitter 1→2→4→8초, 최대 4회
- 400/401/403: 자동 재시도 금지, 요청·인증·권한 수정
- safety block: 명확한 transcript 경계로 한 번만 재요청하고 계속되면 격리
- Batch 일부 실패: 실패한 `request_key`만 새 작업으로 제출
- 모델 변경: 같은 sample을 덮어쓰지 않고 새 실험 조건으로 보존

### P6. 블라인드 사람 평가

[`emotion-rubric-v1.md`](emotion-rubric-v1.md)를 사용해 샘플마다 독립 평가자 3명이
먼저 지각 감정을 기록하고, 그 뒤 맥락 적절성을 평가한다. `intended_emotion`은 모든
원평정이 끝난 뒤 분석 단계에서만 결합한다.

완료 게이트:

- 항목당 유효 평가자 3명
- 주의 문항 통과
- 범주형 Krippendorff α와 순서형 α/ICC 보고
- 신뢰도 미달 축은 루브릭 교육 후 재평가
- 원평정·불일치를 버리지 않고 집계본과 함께 보존

## 아직 실행하지 않는 것

- Gemini API/Cloud TTS 호출과 비용 발생
- 사람 승인 없는 XPersona 문장의 자동 자연화 및 그 결과를 “원문”으로 표시하는 일
- 합성 음성을 실제 사람의 내적 감정 정답으로 취급하는 일
- 기존 100개 시나리오 음성 작업이나 다른 세션의 음원 조사 결과와 provenance를
  합치는 일
