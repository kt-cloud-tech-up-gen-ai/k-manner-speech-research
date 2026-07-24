# UFFV-12 파생 연구 — 맥락 기반 억양·전달 태도 적절성 평가

- 작성일: 2026-07-22
- 대상 프로젝트: K-Manner Speech
- 권고 Jira 유형: UFFV-12의 파생 Discovery/PoC 작업
- 권고 축 이름: `contextual_delivery_appropriateness` (`맥락 기반 전달 태도 적절성`)

## Executive summary

### 결론

UFFV-12의 `pronunciation_clarity`를 억양 평가로 바꾸면 안 된다. 기존 UFFV-12는 이미
발음 명료도, 운율 자연스러움, 정서 단서 현저성, 화용 적절성을 분리했지만,
**“청자에게 이렇게 들리는 전달 태도가 이 장면에서 적절한가”**를 판정하는 축은 없다.
따라서 발음을 대체하는 수정이 아니라 `contextual_delivery_appropriateness`라는 별도
파생 작업이 필요하다.

새 축은 다음 세 질문을 반드시 분리해야 한다.

1. **관찰:** 이 발화가 청자에게 어떤 전달 태도로 들리는가?
2. **환경:** 높은 음량·속도·강세가 소음, 거리, 긴급성, 마이크 문제 때문에 필요한가?
3. **적합성:** 그 전달 태도가 화행, 관계, 격식, 직전 맥락, 장소의 규범에 맞는가?

단일 발화만으로 “실제로 화가 났다”, “외국인이라서 그런 억양이 나왔다”처럼 내적 상태나
원인을 귀속해서는 안 된다. 제품이 말할 수 있는 것은 **청자 지각**, **관찰된 음향 근거**,
**주어진 상황과의 적합성**, **더 안전한 대안**까지다.

### 핵심 연구 판단

| 판단 | 결론 | 신뢰도 |
|---|---|---:|
| UFFV-12와 별도 축이 필요한가 | 필요. 기존 5개 축 어디에도 전달 태도와 상황의 합치가 없음 | 높음 |
| 음향만으로 화남·설렘·소음 속 발성을 구분할 수 있는가 | 불충분. 고각성 음향 단서가 여러 상태에서 겹침 | 높음 |
| 대화·환경 맥락이 필요한가 | 필수. 소음, 화행, 관계, 직전 사건이 판정을 바꿈 | 높음 |
| L1 습관을 자동으로 원인 판정할 수 있는가 | 단일 턴에서는 불가. 연구용 집단 분석과 개인 피드백을 분리해야 함 | 높음 |
| 기존 공개 데이터로 바로 학습 가능한가 | 직접 적합한 L2 한국어 ‘억양 적절성’ 데이터는 없음 | 높음 |
| VAD만으로 사용자 요구를 모두 다룰 수 있는가 | 불가. 장난·진지함·농담·긴급성 같은 상호작용 태도 축이 추가로 필요 | 높음 |
| 정확한 점수 경계와 클래스 수 | 한국어 청자 실험 전에는 확정 불가 | 중간 이하 |

## 1. UFFV-12에서 발견된 정확한 공백

현재 루브릭은 다음과 같이 구성되어 있다.

| 기존 축 | 현재 질문 | 새 요구를 충족하지 못하는 이유 |
|---|---|---|
| `pronunciation_clarity` | 음절·음소가 알아들을 수 있게 실현됐는가 | 억양이나 상황 적합성과 다른 문제 |
| `prosody_naturalness` | 휴지·속도·문말 억양·리듬이 언어적으로 자연스러운가 | 자연스럽지만 상황에는 과격하거나 장난스러울 수 있음 |
| `emotion_cues` | 정서 단서가 얼마나 드러나며 valence/arousal이 무엇인가 | 드러난 태도가 상황에 적절한지는 판정하지 않음 |
| `politeness_appropriateness` | 높임말·완곡성·호칭·직접성이 관계에 맞는가 | 현재 계약상 감정/억양을 화용 점수 입력으로 쓰지 못함 |
| `task_success` | 요청·보고·거절 등 과업을 달성했는가 | 태도가 어울리지 않아도 과업 자체는 달성될 수 있음 |

기존 루브릭은 “화가 난 것 같다 → 화용 감점”을 금지한다. 이 보호 장치는 유지해야 한다.
새 축은 감정 라벨을 화용 점수에 몰래 넣는 방식이 아니라, **시나리오가 허용하는 전달 태도
범위와 관찰된 전달 태도를 명시적으로 비교하는 별도 축**이어야 한다.

관련 구현 기준선은 제품 저장소에 있다.

- [`docs/eval-rubric.md`](https://github.com/kt-cloud-tech-up-gen-ai/k-manner-speech-figma/blob/main/docs/eval-rubric.md)
- [`docs/labeling-guide.md`](https://github.com/kt-cloud-tech-up-gen-ai/k-manner-speech-figma/blob/main/docs/labeling-guide.md)
- [`docs/poc-report-uffv12.md`](https://github.com/kt-cloud-tech-up-gen-ai/k-manner-speech-figma/blob/main/docs/poc-report-uffv12.md)
- [`poc/eval-engine/src/poc/common/prompts.py`](https://github.com/kt-cloud-tech-up-gen-ai/k-manner-speech-figma/blob/main/poc/eval-engine/src/poc/common/prompts.py)

## 2. 근거 종합

### 2.1 높은 음량·높은 F0·빠른 속도는 ‘화남’의 전용 표지가 아니다

한국어 감정 음성 연구에서도 기쁨과 분노 모두 다른 정서보다 운율적 accent가 많이 나타났다.
즉 일부 고각성 단서는 감정 간에 겹친다. 음성은 화자, 어휘, 문화, 생리, 정서 정보가
뒤섞인 신호이므로 화자·어휘 변이를 보정하지 않은 절대값 판정도 위험하다
([한국어 감정 음성 운율 연구](https://www.isca-archive.org/speechprosody_2010/lee10b_speechprosody.html),
[화자·어휘 변이 보정 연구](https://doi.org/10.1016/j.specom.2013.07.011)).

한국어 공손성 연구에서는 pitch보다 loudness가 더 일관된 단서였고, 여러 화자의 절대값을
섞었을 때보다 **같은 화자의 두 발화를 비교할 때** 공손성 인식이 좋아졌다. 이는 현재 구현의
고정 F0 기준보다 화자 내 상대 변화와 세션 기준선이 중요하다는 근거다
([Korean phonetic politeness](https://doi.org/10.1016/j.pragma.2014.02.011),
[loudness와 Korean deference](https://doi.org/10.1177/0023830918824344)).

**설계 함의:** `f0_mean_hz`, 절대 dB, 절대 속도 하나로 감정이나 적절성을 결정하지 않는다.
화자 내 z-score, 발화 내 contour, 기준 발화 대비 변화, 음질과 환경을 함께 사용한다.

### 2.2 한국어 억양 형태와 화용 의미는 일대일 대응이 아니다

K-ToBI는 한국어 IP 문말 경계 억양이 문장 유형과 화용 의미를 전달하지만, 같은 의미를
여러 경계음이 나타내고 같은 경계음이 여러 의미를 가질 수 있다고 명시한다. 2024년 자연대화
군집 연구도 형태-의미 매핑이 단순하지 않고 형태통사·사회언어학적 변이를 함께 고려해야 한다고
보고한다
([K-ToBI](https://linguistics.ucla.edu/people/jun/ktobi/k-tobi.html),
[Jeon et al., 2024](https://www.isca-archive.org/speechprosody_2024/jeon24_speechprosody.pdf)).

**설계 함의:** 문말 상승·하강 패턴을 곧바로 “질문”, “비꼼”, “화남”으로 변환하지 않는다.
종결어미, 담화 위치, 화행, 직전 턴과 함께 해석한다.

### 2.3 소음 속 발성은 화남처럼 보이는 강한 음성을 만든다

Lombard effect는 소음 속에서 말하는 사람이 명료도를 유지하기 위해 음량뿐 아니라 지속시간과
F0도 바꾸는 현상이다. 따라서 공사장·클럽·군중·원거리 대화의 큰 소리는 분노가 아니라
환경 적응일 수 있다
([Lombard effect 실험](https://pmc.ncbi.nlm.nih.gov/articles/PMC3985863/)).

최근 SER 연구에서도 배경 환경 설명을 입력으로 사용했을 때 저 SNR 조건의 감정 속성 예측이
환경 비인지 기준선보다 개선됐다. 소음은 단순 전처리 문제가 아니라 판정 맥락이다
([환경 설명 기반 SER](https://arxiv.org/abs/2407.17716)).

**설계 함의:** `noise_expected`, `observed_snr`, `communication_distance`, `channel`,
`device_retry`를 입력에 넣는다. 소음이 실제 녹음에 잡히지 않는 헤드셋 상황도 있으므로
오디오만으로 장소를 추측하지 말고 시나리오 메타를 우선한다.

### 2.4 정서 인식과 정서 표현의 적절성은 다른 문제다

상황을 무시한 정서 인식은 양파를 썰며 우는 사람을 슬픔으로 오판하는 식의 오류를 만든다.
기존 연구도 “무슨 정서인가”뿐 아니라 “그 상황에 적절한가”를 별도 문제로 모델링했다
([contextual appropriateness 연구](https://eprints.lib.hokudai.ac.jp/dspace/bitstream/2115/64118/1/531-3109-1-PB.pdf)).

직장 감정 표현 연구에서는 같은 정서라도 고객·동료 등 대상에 따라 기대되는 표현 강도가
달랐다. 즉 적절성은 정서 종류 하나가 아니라 **대상, 강도, 장면 규범**의 함수다
([Diefendorff & Greguras](https://doi.org/10.1177/0149206308321548)).

**설계 함의:** `perceived_delivery`와 `appropriateness`를 같은 출력 필드나 같은 라벨로
합치지 않는다. “화난 듯 들림”과 “이 맥락에서 부적절함” 사이에는 별도의 판정 단계가 필요하다.

### 2.5 장난·농담·비꼼은 감정 클래스가 아니라 상호작용 태도다

아이러니와 비꼼은 어휘 내용, 운율, 관계, 직전 발화의 불일치로 드러난다. 운율만으로도
아이러니한 태도를 지각할 수 있지만, 비꼼과 친근한 teasing은 friendliness와 관계 맥락에 따라
달라진다
([ironic intention과 prosody](https://doi.org/10.3758/s13415-020-00849-7)).

UR-FUNNY도 유머를 텍스트 단독이 아니라 어휘, 음향, 영상과 앞선 문맥이 결합된 행동으로
다룬다
([UR-FUNNY](https://aclanthology.org/D19-1211/)).

**설계 함의:** `playfulness`, `sincerity`, `warmth`, `urgency`를 valence/arousal과
분리한다. “농담 감지”와 “이 자리에서 농담해도 되는가”도 서로 다른 라벨이다.

### 2.6 L1 영향은 실재할 수 있지만, 개인 발화의 원인으로 단정할 수 없다

교차문화 음성 정서 인식 메타분석은 문화권 밖에서도 우연 이상으로 정서를 인식하지만
자기 문화권 이점도 있음을 보였다. L2 능력이 정서 운율 인식에 미치는 영향도 정서 종류에 따라
단순 증가가 아니었다
([cross-cultural meta-analysis](https://doi.org/10.1177/1754073919897295),
[L2 emotional prosody](https://doi.org/10.1371/journal.pone.0156855)).

베트남어권 한국어 학습자 연구도 결과가 일관되지 않는다. 한 연구는 음절 길이·휴지·구 억양·
문장 유형별 경계 억양 차이를 보고했지만, 다른 연구는 한국인과 차이가 작다고 보고했다
([베트남 학습자 운율 연구](https://www.dbpia.co.kr/journal/detail?nodeId=T16678305),
[베트남 학습자 억양 음성학 연구](https://doi.org/10.24227/jkll.2020.02.36.191)).

**설계 함의:** 제품 판정에서 `speaker_l1`을 원인 추론 피처로 쓰지 않는다. L1은 데이터셋
층화, 오류율 감사, 교육 연구에만 사용한다. 사용자에게는 “외국인 억양 때문”이 아니라
“이 구간의 높은 성량과 짧은 문말이 단정적으로 들릴 수 있음”처럼 관찰 가능한 근거를 말한다.

### 2.7 단일 감정 라벨보다 차원+복수 범주+신뢰도가 적합하다

W3C EmotionML은 정서를 category 하나로만 표현하지 않고 dimension, appraisal,
action tendency, intensity, confidence를 함께 표현할 수 있게 한다. 서로 다른 표현의 confidence도
분리할 수 있다
([EmotionML](https://www.w3.org/TR/emotionml/),
[EmotionML vocabularies](https://www.w3.org/TR/emotion-voc/)).

GEMEP는 18개 affective state를, MSP-Podcast는 주 범주·복수 보조 범주와
valence/arousal/dominance를 함께 사용한다. 한국어 KEMDy20도 7개 범주와 5점
valence/arousal을 10명 관찰자로 라벨링한다
([GEMEP](https://www.unige.ch/cisa/gemep),
[MSP-Podcast](https://arxiv.org/abs/2509.09791),
[ETRI KEMDy20](https://epretx.etri.re.kr/dataDetail?id=318&lang=ko)).

**설계 함의:** 하나의 `emotion="angry"` 대신 차원, 복수 지각 범주, 상호작용 태도,
각 항목의 confidence를 저장한다.

### 2.8 대화 맥락과 관찰자 관점이 정답 정의의 일부다

MELD는 대화 맥락과 멀티모달 정보의 중요성을 보였고, ISO 24617-2는 대화 기여를 화행 단위로
분절·주석하는 표준 틀을 제공한다
([MELD](https://aclanthology.org/P19-1050/),
[ISO 24617-2](https://www.iso.org/standard/76443.html)).

K-EmoCon은 자연스러운 양자 토론에서 자기보고, 상대방, 외부 관찰자 세 관점을 별도로 제공한다.
이는 “실제로 느낀 정서”와 “상대에게 전달된 정서”가 같은 정답이 아님을 데이터 구조로 보여준다
([K-EmoCon](https://pmc.ncbi.nlm.nih.gov/articles/PMC7479607/)).

**설계 함의:** 이 제품의 주 정답은 내적 감정이 아니라 **한국어 청자가 지각한 전달 태도와
그 장면의 적합성**이다. 발화자 자기보고는 연구용 보조 라벨로만 둔다.

## 3. 권고 평가 모델

### 3.1 축 이름

`prosody_appropriateness`보다 `contextual_delivery_appropriateness`를 권한다.
사용자 요구에는 억양뿐 아니라 성량, 속도, 음질, 웃음, 한숨, 망설임, 강세, turn timing이
들어가기 때문이다. UI에는 **“상황에 맞는 말투”** 또는 **“전달 태도”**가 더 이해하기 쉽다.

### 3.2 세 층의 출력

#### A. 관찰된 전달 특성 — 내적 상태가 아님

```json
{
  "dimensions": {
    "valence": {"value": -0.3, "confidence": 0.55},
    "arousal": {"value": 0.8, "confidence": 0.86},
    "dominance": {"value": 0.6, "confidence": 0.68},
    "intensity": {"value": 0.9, "confidence": 0.90}
  },
  "stances": {
    "playfulness": 0.1,
    "sincerity": 0.7,
    "warmth": 0.2,
    "urgency": 0.8,
    "hesitation": 0.1
  },
  "perceived_categories": [
    {"label": "anger_like", "probability": 0.48},
    {"label": "urgent_warning", "probability": 0.41}
  ]
}
```

`anger_like`는 “화가 났다”가 아니라 “청자에게 화난 말투와 일부 특성을 공유해 들릴 수 있다”는
지각 라벨이다. 복수 후보와 confidence를 허용한다.

#### B. 환경·대화 맥락

```json
{
  "environment": {
    "noise_expected": "high",
    "noise_source": "construction",
    "communication_distance": "far",
    "channel": "in_person",
    "device_retry": false
  },
  "interaction": {
    "speech_act": "safety_warning",
    "relationship": "coworker",
    "power": "equal",
    "closeness": "work_peer",
    "formality": "semi_formal",
    "publicness": "public",
    "urgency": "immediate",
    "prior_turns": [],
    "eliciting_event": "falling_material"
  },
  "expected_delivery": {
    "arousal_range": [0.6, 1.0],
    "intensity_range": [0.7, 1.0],
    "required_stances": ["urgent"],
    "allowed_stances": ["firm", "loud"],
    "discouraged_stances": ["playful"]
  }
}
```

`expected_delivery`는 LLM이 매번 사회 규범을 즉흥 생성하지 않도록 시나리오 저자가 범위를
미리 정의한다. 하나의 정답 감정이 아니라 **허용 범위**를 둔다.

#### C. 적절성 판정

```json
{
  "contextual_delivery_appropriateness": {
    "score": 92,
    "band": "appropriate",
    "confidence": 0.84,
    "environmental_justification": "supported",
    "evidence": [
      {"kind": "span", "start_sec": 0.2, "end_sec": 1.3,
       "detail": "높은 성량과 빠른 시작"},
      {"kind": "context", "detail": "고소음 공사장·즉시 안전 경고"}
    ],
    "comment": "큰 소리와 강한 시작이 즉시 위험을 알리는 이 상황에는 적절했습니다."
  }
}
```

### 3.3 판정 band

| 점수 | band | 앵커 |
|---:|---|---|
| 85~100 | `appropriate` | 전달 태도가 허용 범위 안이며 과업을 돕는다 |
| 60~84 | `acceptable_marked` | 이해·관계 손상은 없지만 다소 강하거나 약하게 들린다 |
| 40~59 | `potential_mismatch` | 맥락과 어긋나 오해 가능성이 있으나 다른 해석도 가능하다 |
| 0~39 | `clear_mismatch` | 충분한 맥락·음질·라벨러 합의 하에서 명확히 부적절하다 |
| — | `withheld` | 음질, 맥락, 발화 길이, 라벨 불일치 때문에 판정할 수 없다 |

0~100은 기존 API와의 호환을 위한 순서형 점수다. 실제 차이는 band가 우선이며 72와 73을
등간척도로 해석하면 안 된다.

## 4. 판정 흐름

```text
오디오 + 전사 + 시나리오
        │
        ├─ 음질/SNR/클리핑/마이크 문제 확인 ─ 불충분 → withheld + 재녹음 안내
        │
        ├─ 화자 기준선 대비 음향·운율·상호작용 태도 추출
        │
        ├─ 화행·관계·장소·소음·긴급성으로 허용 전달 범위 조회
        │
        ├─ 관찰 프로필과 허용 범위 비교
        │
        └─ band + confidence + 음향 근거 + 맥락 근거 + 실행 가능한 대안
```

중요한 부정 규칙:

- 소음 메타가 없다고 “조용한 장소”로 가정하지 않는다.
- `speaker_l1`, 국적, 성별, 연령을 적절성 입력으로 쓰지 않는다.
- `anger_like=true`만으로 감점하지 않는다.
- 음향 근거 없이 텍스트의 부정 어휘만으로 말투를 판정하지 않는다.
- 장난/비꼼 판정은 직전 맥락과 관계 정보가 없으면 유보한다.
- 학습자의 내적 감정, 성격, 공격성, 진실성을 단정하지 않는다.

## 5. 요구 사례를 평가 축으로 변환

| 사례 | 관찰할 전달 특성 | 필요한 맥락 | 권고 판정 원리 |
|---|---|---|---|
| 공사장·클럽에서 소리침 | 높은 intensity/arousal, 발성 노력 | 소음·거리·채널 | 소음과 의사소통 필요가 확인되면 감점하지 않음 |
| 실제로 화낼 만한 사건 | anger-like, 강세, 낮은 warmth | 사건, 대상, 긴급성, 권력 관계 | 화남 자체가 아니라 강도·대상·표현 방식이 허용 범위인지 판단 |
| 외국어 운율 전이 가능성 | 반복되는 contour·휴지 패턴 | 여러 중립 장면의 화자 기준선 | 개인 턴 원인으로 단정 금지; 교육 연구용 패턴으로만 분석 |
| 설레는/기대하는 상황 | positive valence, high arousal, warmth | 좋은 소식·만남·축하 맥락 | 장면과 일치하면 적절; 공식 장면에서는 강도만 조정 가능 |
| 장난치면 안 되는 상황 | playfulness, laughter, exaggerated contour | 조문·사과·안전·징계 등 | 높은 playfulness가 필수 sincerity와 충돌하면 감점 |
| 장난쳐도 되는 상황 | playfulness, warmth, shared laughter | 친밀도·상호 반응·사전 합의 | 친밀한 banter이고 상대 불편 단서가 없으면 적절 |
| 농담·비꼼 구분 | playfulness, sincerity, semantic-prosodic incongruity | punchline 전 문맥, 관계, 상대 반응 | 농담 여부와 허용 여부를 별도 판정; 맥락 부족 시 유보 |
| 슬픔·위로 | low valence/arousal, 부드러운 성량 | 상실·실패·위로 화행 | 과도한 활기·장난이 required empathy와 충돌하는지 판단 |
| 기쁨·축하 | positive valence, arousal, warmth | 성취·좋은 소식 | 표현 부족은 자연스러움 오류가 아니라 전달 효과 코칭 대상 |
| 당황·놀람 | suddenness, pitch excursion, hesitation | 예상 밖 사건·응답 압박 | 짧은 순간은 허용; 과업을 방해하면 강도·회복을 코칭 |

## 6. 벤치마크와 라벨링 설계

### 6.1 공개 데이터의 용도와 한계

| 데이터 | 쓸 수 있는 것 | 직접 정답으로 부족한 이유 |
|---|---|---|
| IEMOCAP | 양자 대화, scripted/improvised, 범주·차원 라벨 | 영어·배우 중심, 상황 적절성 라벨 없음 |
| MELD | 다자 대화와 직전 문맥 | TV 대본, 한국어/L2 아님 |
| GEMEP | 18개 affective state의 넓은 taxonomy | 연기 데이터, 사회적 적절성 없음 |
| MSP-Podcast | 자연 발화, 다중 범주, VAD, 화자·환경 다양성 | 영어, 장면 규범 라벨 없음 |
| KEMDy20 | 한국어 자유대화, 범주+VA, 10명 관찰자 | 적절성·L2 라벨 없음; 현재 ETRI 배포판의 WAV 제공 상태도 재확인 필요 |
| K-EmoCon | self/partner/observer 관점 분리, 자연 양자 대화 | 한국어 학습자 말투 적절성 데이터가 아님 |
| UR-FUNNY/MUStARD | 유머·비꼼과 문맥 | 영어 영상 콘텐츠, 한국 사회 관계 라벨 없음 |

결론적으로 공개 데이터는 pretraining·taxonomy·annotation 참고용이다. 핵심 검증에는
**L2 한국어 상황-전달 태도 적절성 데이터셋을 새로 수집**해야 한다.

### 6.2 최소 PoC 설계

- 시나리오 12종: 안전 경고, 서비스 안내, 상급자 요청, 동료 이의 제기, 사과, 거절,
  축하, 위로, 놀람, 친한 사이 장난, 공식 발표, 시끄러운 장소 대화.
- 시나리오당 전달 변형 4종: 적합, 과도한 고각성, 과도한 저각성, 의미-운율 불일치.
- 각 cell당 최소 6명: 12 × 4 × 6 = **288 발화**.
- 실발화 검증은 별도로 **200개 이상** 추가. TTS는 회귀 테스트에만 사용.
- 최소 30명, 화자당 16발화 이하. 베트남어권 30% 이상, 다른 L1과 한국어 모어 대조 포함.
- train/dev/test는 발화가 아니라 **화자 단위로 분리**한다.
- quiet/noisy를 같은 화자가 말하는 paired recording으로 수집해 Lombard 효과를 직접 대조한다.
- 같은 문장×다른 상황, 같은 상황×다른 전달 태도의 counterfactual pair를 반드시 포함한다.

### 6.3 라벨러 절차

1. 한국어 모어 청자 5명 이상이 **오디오만** 듣고 전달 특성·복수 지각 범주를 라벨링한다.
2. 별도 세션 또는 별도 라벨러가 **맥락을 공개**한 뒤 적절성을 5점 척도로 평가한다.
3. 한국어교육/화용 전문가 2명 이상이 허용 전달 범위와 피드백 예시를 검수한다.
4. 발화자가 의도한 태도는 자기보고로 별도 저장하되, 청자 지각 정답과 합치지 않는다.
5. 라벨러에게 L1·국적을 숨긴다. 조건명, 엔진 예측, 목표 점수도 숨긴다.
6. 불일치는 삭제하지 않고 label distribution과 `withheld_expected`로 보존한다.

KEMDy20의 10명 외부 관찰자와 복수/동률 라벨, MSP-Podcast의 5명 이상 다중 라벨,
K-EmoCon의 3관점 분리는 이 절차의 참고 모델이다.

### 6.4 지표

| 목적 | 지표 |
|---|---|
| 적절성 순서 일치 | 전문가 평균 대비 Spearman ρ, ordinal Krippendorff α |
| band 분류 | macro-F1, class별 precision/recall |
| VAD 차원 | CCC 또는 Spearman ρ |
| 복수 전달 범주 | macro-F1 + label distribution divergence |
| 맥락 민감성 | 같은 오디오-다른 맥락 pair에서 기대 방향으로 점수가 바뀐 비율 |
| 소음 면책 | 정당한 고소음 발성의 `false_inappropriate_rate` |
| 과잉 단정 | 저신뢰/모호 샘플에서 단일 감정 확정률 |
| L1 공정성 | matched-condition false-inappropriate rate의 L1 집단 간 최대 격차 |
| confidence | Brier score/ECE와 coverage-risk curve |

## 7. 권고 Jira 초안

### Summary

**[UFFV-12 파생] 맥락 기반 억양·전달 태도 적절성 평가 PoC**

### Background

UFFV-12는 발음 명료도와 운율 자연스러움, 정서 단서, 화용 적절성을 평가하지만,
발화가 화남·설렘·장난·진지함·슬픔·기쁨·당황 등으로 들릴 때 그 전달 태도가 장소,
화행, 관계, 소음, 긴급성, 직전 대화에 적절한지는 평가하지 않는다. 특히 공사장·클럽의
고소음 발성을 분노로 오인하거나 L1 억양을 무례함으로 오인하지 않도록 별도 검증이 필요하다.

### User story

한국어 학습자로서, 내 억양을 원어민처럼 만드는 점수가 아니라 **내 말투가 이 상황에서
어떻게 들릴 수 있고 왜 적절하거나 오해를 부를 수 있는지** 근거와 수정 방법을 받고 싶다.

### In scope

- 전달 태도 taxonomy와 상황 적절성 루브릭
- 소음·거리·긴급성·관계·화행을 포함한 입력 스키마
- `perceived_delivery`와 `contextual_delivery_appropriateness` 분리 출력
- 화자 기준선 기반 음향 특징, confidence, withheld
- human-labeled L2 Korean counterfactual benchmark
- 장난/진지함/농담/비꼼/슬픔/기쁨/당황/고각성 발성 시나리오
- L1·소음에 대한 false-positive 및 공정성 감사

### Out of scope

- 화자의 실제 내적 감정, 성격, 공격성, 진실성 진단
- 단일 발화에서 “L1 습관이 원인”이라고 판정
- 방언·외국인 억양을 원어민 억양으로 동화시키는 점수
- 정신건강·의학적 상태 추론
- 영상 표정/생체신호 기반 감정 추론
- 공개 데이터만으로 제품 정확도를 주장하는 것

### Acceptance Criteria

1. **AC1 — 축 분리:** 기존 5개 축을 변경하지 않고
   `contextual_delivery_appropriateness`를 별도 정의한다. 감정 지각과 적절성 필드가
   스키마에서 분리되어야 한다.
2. **AC2 — 맥락 계약:** `speech_act`, 관계/권력/친밀도, 격식, prior turns,
   eliciting event, 소음/거리/채널/긴급성, expected delivery range가 입력에 포함된다.
   필수 맥락 결측 시 적절성 confidence < 0.60 및 `withheld`를 반환한다.
3. **AC3 — 비귀속 규칙:** 신원·L1·성격·내적 감정을 원인으로 단정하는 출력은 계약 위반이다.
   low-confidence 샘플의 단일 감정 확정률은 0%여야 한다.
4. **AC4 — 벤치마크:** 최소 288개 대조 발화와 200개 이상 자연 L2 실발화를 구축하고,
   화자 단위 split, quiet/noisy pair, same-audio/different-context pair를 포함한다.
5. **AC5 — 라벨 신뢰도:** 20개 calibration gate에서 ordinal Krippendorff α ≥ 0.667.
   미달 시 본 라벨링을 중단하고 루브릭을 수정한다. 최종 목표는 α ≥ 0.80이다.
6. **AC6 — 타당도:** gradable test item에서 전문가 평균 대비 적절성 Spearman ρ ≥ 0.60,
   band macro-F1 ≥ 0.65. 3회 반복 평균±편차로 보고한다.
7. **AC7 — 맥락·소음 안전성:** counterfactual context 방향 정확도 ≥ 0.80,
   정당한 고소음 발성의 false-inappropriate rate ≤ 10%.
8. **AC8 — 공정성:** 동일 조건을 매칭했을 때 L1 집단 간 false-inappropriate rate 격차를
   보고하고 최대 격차 10%p 이하를 목표로 한다. 표본 부족 시 통과를 주장하지 않는다.
9. **AC9 — 설명 가능성:** 모든 감점은 오디오 span 1개 이상과 맥락 근거 1개 이상을 가진다.
   60점 미만이면 재발화 가능한 대안 말투 또는 연습 cue를 제공한다.
10. **AC10 — 운영성:** p95 지연과 턴당/월 비용을 실측 또는 명시된 가정으로 분해 보고한다.
    기존 5초 목표를 적용할지는 제품 결정으로 명시한다.
11. **AC11 — 법·정책 검토:** EU 교육기관 배포 가능성이 있으면 구현 전 별도 법률 검토를
    완료한다. 용어를 ‘전달 태도’로 바꾸는 것만으로 규제 대상에서 벗어났다고 간주하지 않는다.

### Deliverables

- `docs/contextual-delivery-rubric.md`
- `docs/contextual-delivery-labeling-guide.md`
- 입력/출력 JSON Schema 개정안
- 시나리오별 `expected_delivery` manifest
- 라벨링 시트와 agreement 스크립트
- PoC 3안 비교 및 failure analysis
- L1/소음/counterfactual 감사 보고서
- Jira 결정용 1페이지 결과 요약

### 권고 분할

이 티켓을 바로 구현 티켓으로 잡으면 taxonomy와 정답이 계속 바뀐다. 다음 네 작업으로
순차 분할하는 편이 안전하다.

1. **Discovery:** taxonomy, 루브릭, 맥락 스키마, 규제 검토
2. **Data:** 사람 녹음, counterfactual 설계, 이중 패스 라벨링
3. **PoC:** 음향+맥락 모델 2~3안 비교, confidence/withheld 구현
4. **Pilot:** 실제 L2 학습자 피드백 수용성, 부당 감점·정서 단정 체감 검증

## 8. 구현 방향

### 8.1 음향 계층

현재 추출기의 F0, 강도, 속도, 휴지를 유지하되 다음을 보강한다.

- eGeMAPS를 재현 가능한 baseline feature set으로 추가
  ([GeMAPS paper](https://doi.org/10.1109/TAFFC.2015.2457417)).
- F0와 intensity의 절대값보다 화자/세션 내 정규화 값을 우선.
- K-ToBI 전체 자동 라벨을 곧바로 약속하지 말고 IP-final contour, break, final lengthening을
  한국어 특징으로 점진 추가.
- laughter, sigh, breath, clipping, overlap, SNR, reverb, device gain을 별도 품질/태도 feature로 분리.
- 배경 소음 제거가 정서·태도 cue까지 지우는지 clean/noisy pair로 검증.

### 8.2 맥락 계층

- ISO 24617-2를 참고해 `speech_act`를 표준화.
- 각 시나리오가 `expected_delivery` 범위를 소유하게 한다.
- 직전 2~3턴뿐 아니라 `eliciting_event`, `target_of_affect`, `urgency`, `publicness`를 넣는다.
- scenario author의 기대 범위와 전문가 검수 버전을 manifest에 고정한다.

### 8.3 채점 계층

- 1차: 음질·환경 적합성 및 유보 여부.
- 2차: 오디오 중심 `perceived_delivery`.
- 3차: context 중심 expected/observed 비교.
- 4차: evidence 강제와 후광 방지 후처리.

UFFV-12에서 다중 LLM 호출이 정확도를 높이지 못했으므로, 처음부터 복잡한 multi-pass를
전제하지 않는다. 단일 구조화 호출을 baseline으로 두고, 분리 호출은 오류 감소가 실측될 때만
채택한다.

## 9. 규제·윤리 주의

EU AI Act는 직장과 교육기관에서 자연인의 감정·의도를 생체 데이터로 추론하는 AI를 원칙적으로
금지하고 있으며, 해당 금지는 2025년 2월부터 적용됐다. EU 교육기관 B2B 배포라면 이 기능은
제품 가치 이전에 법적 가능성을 검토해야 한다
([EU 집행위원회 AI Act 안내](https://digital-strategy.ec.europa.eu/en/policies/regulatory-framework-ai),
[Regulation (EU) 2024/1689](https://eur-lex.europa.eu/eli/reg/2024/1689/oj)).

소비자 자기주도 학습 앱이 동일하게 ‘교육기관 영역’에 해당하는지는 배포 형태와 실제 기능에
따라 달라질 수 있으므로 이 문서는 법률 결론을 내리지 않는다. 다만 다음은 제품 요구로 둔다.

- 점수를 입학, 성적, 고용, 징계에 사용하지 않는다.
- 사용자가 듣는 인상과 관찰 근거를 제공하고 내적 감정 판정을 피한다.
- 명시적 동의, 삭제, 보존기간, 음성 비식별 정책을 기존 UFFV-12와 연결한다.
- 모델 불확실성과 다른 가능한 해석을 UI에 표시한다.

## 10. 남은 연구 질문

1. 한국어 청자가 안정적으로 합의하는 stance 최소 집합은 몇 개인가?
2. 장난과 비꼼을 audio-only에서 어느 정도 구분할 수 있으며 context 공개 후 얼마나 개선되는가?
3. noisy setting에서 실제 Lombard speech와 acted shouting의 청자 지각 차이는 무엇인가?
4. 화자 기준선은 한 세션의 중립 2~3턴으로 충분한가, 장기 기준선이 필요한가?
5. 베트남어권·중국어권·우즈베크어권별 false-inappropriate gap은 어디서 생기는가?
6. 피드백이 억양 동화를 강요하지 않으면서 실제 오해 가능성을 줄이는가?
7. institutional deployment 없이 소비자 self-coaching으로 한정해도 EU 규제상 emotion
   inference로 평가되는가?

## 11. 최종 권고

**Go — 단, 바로 모델 구현이 아니라 Discovery/Data부터 시작한다.**

가장 작은 올바른 첫 단계는 다음 세 산출물이다.

1. `contextual_delivery_appropriateness` 루브릭 v0.1
2. 시나리오별 `expected_delivery` manifest 12종
3. 24개 counterfactual audio pair를 이용한 한국어 모어 청자 calibration

이 24개에서 라벨러가 “화남처럼 들림”과 “상황에 부적절함”을 안정적으로 분리하지 못하면
자동화 범위를 줄여야 한다. 반대로 α ≥ 0.667과 명확한 pair 방향성이 나오면 288개 PoC로
확장한다.

## Sources

### 표준·한국어 운율

- [W3C EmotionML 1.0](https://www.w3.org/TR/emotionml/)
- [W3C EmotionML Vocabularies](https://www.w3.org/TR/emotion-voc/)
- [ISO 24617-2:2020 Dialogue Acts](https://www.iso.org/standard/76443.html)
- [GeMAPS](https://doi.org/10.1109/TAFFC.2015.2457417)
- [K-ToBI](https://linguistics.ucla.edu/people/jun/ktobi/k-tobi.html)
- [A cluster analysis of Korean IP-final intonation](https://www.isca-archive.org/speechprosody_2024/jeon24_speechprosody.pdf)

### 정서·맥락·데이터셋

- [IEMOCAP](https://sail.usc.edu/iemocap/iemocap_release.htm)
- [MELD](https://aclanthology.org/P19-1050/)
- [K-EmoCon](https://pmc.ncbi.nlm.nih.gov/articles/PMC7479607/)
- [KEMDy20](https://epretx.etri.re.kr/dataDetail?id=318&lang=ko)
- [MSP-Podcast](https://arxiv.org/abs/2509.09791)
- [GEMEP](https://www.unige.ch/cisa/gemep)
- [UR-FUNNY](https://aclanthology.org/D19-1211/)

### 혼동 요인·적절성·L2

- [Lombard effect 실험](https://pmc.ncbi.nlm.nih.gov/articles/PMC3985863/)
- [환경 설명 기반 noise-robust SER](https://arxiv.org/abs/2407.17716)
- [한국어 정서와 운율 사건](https://www.isca-archive.org/speechprosody_2010/lee10b_speechprosody.html)
- [Compensating for speaker or lexical variabilities in speech for emotion recognition](https://doi.org/10.1016/j.specom.2013.07.011)
- [Towards Context Aware Emotional Intelligence in Machines](https://eprints.lib.hokudai.ac.jp/dspace/bitstream/2115/64118/1/531-3109-1-PB.pdf)
- [Cross-cultural vocal emotion meta-analysis](https://doi.org/10.1177/1754073919897295)
- [Second Language Ability and Emotional Prosody Perception](https://doi.org/10.1371/journal.pone.0156855)
- [Contextualizing Emotional Display Rules](https://doi.org/10.1177/0149206308321548)
- [Immediate online use of prosody for irony](https://doi.org/10.3758/s13415-020-00849-7)
- [Korean phonetic politeness](https://doi.org/10.1016/j.pragma.2014.02.011)
- [Loudness and Korean deference](https://doi.org/10.1177/0023830918824344)
- [베트남인 학습자를 위한 한국어 운율 교육 연구](https://www.dbpia.co.kr/journal/detail?nodeId=T16678305)
- [베트남 학습자의 한국어 억양 음성학 연구](https://doi.org/10.24227/jkll.2020.02.36.191)

### 규제

- [EU AI Act 정책 안내](https://digital-strategy.ec.europa.eu/en/policies/regulatory-framework-ai)
- [Regulation (EU) 2024/1689](https://eur-lex.europa.eu/eli/reg/2024/1689/oj)
