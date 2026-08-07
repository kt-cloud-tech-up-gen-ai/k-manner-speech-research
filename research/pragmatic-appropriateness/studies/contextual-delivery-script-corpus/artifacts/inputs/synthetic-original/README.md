# 신규 대본 5건 작성 매뉴얼

이 디렉터리의 `user-ko-0001.json`부터 `user-ko-0005.json`까지가 실제 작성용
초안이다. 한 파일에 하나의 2화자 대화를 작성한다. 원본 예시는
[`synthetic_original.example.json`](../../../templates/synthetic_original.example.json),
정확한 필드 계약은
[`synthetic-original.schema.json`](../../../schema/synthetic-original.schema.json)에 있다.

현재 다섯 파일의 내용은 완성 대본이 아니라 `TODO`가 포함된 빈 양식이다.

## 가장 빠른 작성 순서

1. 다섯 파일 중 하나를 연다.
2. `schema_version`, `script_id`, `track`은 바꾸지 않는다.
3. `rights.author_id`를 공개 가능한 필명이나 프로젝트 내 작성자 ID로 바꾼다.
4. `context`의 모든 `TODO`와 상황에 맞지 않는 선택값을 바꾼다.
5. `speakers`에서 A와 B의 역할을 적는다.
6. `turns`에 4~10개의 발화를 쓰고, `turn_index`를 0부터 빠짐없이 매긴다.
7. 저장한 뒤 파일 안에 `TODO`가 하나도 남지 않았는지 확인한다.
8. 직접 검토를 마치면 `review_status`를 `draft`에서 `reviewed`로 바꾼다.
   독립적인 사람 검수, 작성자 권리 확인, 프로젝트 라이선스 결정 전에는
   `approved`로 바꾸지 않는다.

## 대본 규칙

- 화자는 정확히 두 명이며 ID는 `A`, `B`를 사용한다.
- 대화는 4~10턴이다. 자연스러운 경우 A와 B가 번갈아 말하도록 작성한다.
- 각 `text`는 2~160자이며, 소리 내 읽었을 때 자연스러운 한국어 문장으로 쓴다.
- 대본 하나만 읽어도 장소, 관계, 문제와 대화 목적을 이해할 수 있어야 한다.
- 실존 개인정보, 불필요한 브랜드명, 위험하거나 모욕적인 내용을 넣지 않는다.
- 영화·드라마·책·인터넷 게시물 등의 문장을 복사하거나 가볍게 바꿔 쓰지 않는다.
  직접 만든 문장일 때만 `original_work_attestation: true`와
  `external_text_copied: false`를 유지한다.
- JSON에는 주석을 쓸 수 없으며 마지막 항목 뒤에 쉼표를 붙이지 않는다.

## 맥락과 권리 필드

`context`의 다음 필드는 정해진 값만 허용한다.

| 필드 | 허용 값 |
|---|---|
| `channel` | `in_person`, `phone`, `video_call`, `voice_message`, `other` |
| `noise_expected` | `low`, `medium`, `high`, `unknown` |
| `communication_distance` | `near`, `medium`, `far`, `remote` |
| `publicness` | `private`, `semi_public`, `public` |
| `urgency` | `low`, `normal`, `high`, `immediate` |

`power`, `closeness`, `formality`, `speech_acts`는 상황을 일관되게 설명하는 짧은
영문 ID로 적는다. 예: `equal`, `work_peer`, `haeyoche`, `request`. 초안 단계에서는
`intended_project_license: null`과 `rights_status: author_confirmation_pending`을
유지한다. 작성자 확인과 프로젝트 라이선스 결정이 끝난 뒤에만 각각 라이선스 ID와
`approved`로 바꾼다.

## 발화별 감정 입력

`intended_emotion`에는 다음 값 중 하나만 쓴다.

| 값 | 의미 |
|---|---|
| `neutral` | 중립 |
| `joy` | 기쁨 |
| `sadness` | 슬픔 |
| `anger_frustration` | 분노·답답함 |
| `anxiety_fear` | 불안·두려움 |
| `surprise` | 놀람 |
| `warmth_playfulness` | 따뜻함·장난스러움 |
| `mixed` | 둘 이상의 감정이 실제로 섞임 |

`emotion_intensity_1to5`는 1이 매우 약함, 3이 뚜렷함, 5가 매우 강함이다.
`delivery_style`에는 TTS 화자가 어떻게 말해야 하는지 짧게 적는다. 예:
`차분하지만 단호하게`, `미안함이 느껴지도록 낮은 목소리로`.

## 다섯 건의 권장 분배

기존 XPersona 후보의 반말·잡담 편향을 보완하기 위한 권장안이며 반드시 따를 필요는
없다.

| 파일 | 권장 상황 |
|---|---|
| `user-ko-0001.json` | 직장 동료의 요청·일정 조율 |
| `user-ko-0002.json` | 고객과 상담원의 불만·사과·해결 |
| `user-ko-0003.json` | 학교에서의 질문·설명·격려 |
| `user-ko-0004.json` | 세대가 다른 가족의 오해·조율 |
| `user-ko-0005.json` | 초면인 두 사람의 정중한 안내·확인 |

## 저장 전 확인

프로젝트 루트에서 남은 `TODO`를 찾는다.

```bash
rg -n 'TODO' research/pragmatic-appropriateness/studies/contextual-delivery-script-corpus/artifacts/inputs/synthetic-original -g '*.json'
```

아무 결과도 나오지 않아야 작성이 끝난 것이다. JSON 구문과 준비된 다섯 양식의
기본 계약은 다음 테스트로 확인한다.

```bash
cd research/pragmatic-appropriateness/studies/contextual-delivery-script-corpus
python3 -m unittest discover -s tests -v
```
