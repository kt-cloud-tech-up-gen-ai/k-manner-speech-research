# 공개 SER 모델 라벨 매핑 (T5)

각 모델의 네이티브 라벨 공간을 gold 7감정(`anger`, `disgust`, `fear`, `happiness`,
`neutral`, `sadness`, `surprise`)으로 대응시킨다.

**매핑 테이블에 없는 소스 라벨이 런타임에 등장하면 예외를 던진다.** 조용한 drop 은 금지다.
기계 판독 가능한 정본은 `src/k_manner_ser_audit/label_mapping.py::LABEL_MAPS` 이고,
`tests/test_label_mapping.py` 가 이 문서·코드·모델 `config.json` 삼자 일치를 검증한다.

## 점수 산출 규칙

- 모델 로짓에 softmax 를 적용해 네이티브 라벨 확률을 얻는다.
- 7감정 각각의 점수 = 대응하는 네이티브 라벨의 확률. **재정규화하지 않는다.**
  gold 의 `human_mean` 은 "그 감정을 지각한 청자 비율"이라 합이 1이 아니고,
  독립 점수를 요구하기 때문이다.
- 대응 소스 라벨이 없는 감정(`unmapped_target`)은 점수 0.0 을 준다.
  이는 모델 역량이 아니라 **라벨 공간 불일치**이므로 실패 분석에서 `label_space_mismatch`
  범주로 분리 보고한다.
- `unmapped` 소스 라벨(예: `Contempt`, `other`)의 확률은 어느 감정에도 더하지 않는다.
  대신 항목별 `unmapped_mass` 로 기록해 커버리지를 보고한다.

## 1. firdhokk/speech-emotion-recognition-with-openai-whisper-large-v3

`WhisperForAudioClassification`, 7-class. 커버리지 7/7.

| 소스 | → |
|---|---|
| `angry` | anger |
| `disgust` | disgust |
| `fearful` | fear |
| `happy` | happiness |
| `neutral` | neutral |
| `sad` | sadness |
| `surprised` | surprise |

## 2. Discidius/Speech-Emotion-Classification

`Wav2Vec2ForSequenceClassification`, CREMA-D 계열 8-class. 커버리지 7/7.

| 소스 | → |
|---|---|
| `ANG` | anger |
| `DIS` | disgust |
| `FEA` | fear |
| `HAP` | happiness |
| `NEU` | neutral |
| `SAD` | sadness |
| `SUR` | surprise |
| `CAL` | **unmapped** — RAVDESS/CREMA 의 `calm` 은 "평온"이며 gold 의 `neutral`(무감정)과 별개 범주다. `NEU` 가 이미 있으므로 흡수하지 않는다 |

## 3. Dpngtm/wav2vec2-emotion-recognition

`Wav2Vec2ForSequenceClassification`, RAVDESS 7-class. **커버리지 6/7 — `neutral` 소스 없음.**

| 소스 | → |
|---|---|
| `angry` | anger |
| `disgust` | disgust |
| `fearful` | fear |
| `happy` | happiness |
| `sad` | sadness |
| `surprised` | surprise |
| `calm` | **unmapped** (아래 참조) |
| — | `neutral` 은 `unmapped_target` → 점수 0.0 고정 |

이 모델은 `neutral` 라벨 자체가 없다. gold 표본의 `neutral` 양성은 239/1,000 이라
이 결손은 지표에 크게 불리하게 작용한다. **모델 역량이 아니라 라벨 공간 불일치**이므로
최종 리포트에서 분리해 보고한다.

`calm → neutral` 로 흡수하는 대안이 있으나 의미가 다르므로 **주 매핑에서는 채택하지 않는다.**
대신 최종 리포트에 **민감도 분석**으로 `calm → neutral` 변형 지표를 함께 싣는다
(원본 확률이 항목별로 보존되므로 재추론 없이 계산 가능하다).

## 4. 3loi/SER-Odyssey-Baseline-WavLM-Categorical

커스텀 `SERModel`(`trust_remote_code=True` 필요), MSP-Podcast Odyssey 8-class. 커버리지 7/7.

| 소스 | → |
|---|---|
| `Angry` | anger |
| `Disgust` | disgust |
| `Fear` | fear |
| `Happy` | happiness |
| `Neutral` | neutral |
| `Sad` | sadness |
| `Surprise` | surprise |
| `Contempt` | **unmapped** — 경멸은 gold 7감정에 대응이 없다 |

## 5. emotion2vec/emotion2vec_plus_large

`funasr` 로더(`model.pt` + `config.yaml`, transformers 포맷 아님). `tokens.txt` 기준 9-class.
커버리지 7/7.

| 소스(`tokens.txt`) | → |
|---|---|
| `生气/angry` | anger |
| `厌恶/disgusted` | disgust |
| `恐惧/fearful` | fear |
| `开心/happy` | happiness |
| `中立/neutral` | neutral |
| `难过/sad` | sadness |
| `吃惊/surprised` | surprise |
| `其他/other` | **unmapped** |
| `<unk>` | **unmapped** |

## 커버리지 요약

| 모델 | 대응된 감정 | `unmapped_target` | `unmapped` 소스 라벨 |
|---|---|---|---|
| firdhokk whisper-large-v3 | 7/7 | — | 0개 |
| Discidius | 7/7 | — | `CAL` |
| Dpngtm | **6/7** | `neutral` | `calm` |
| 3loi WavLM-Odyssey | 7/7 | — | `Contempt` |
| emotion2vec_plus_large | 7/7 | — | `其他/other`, `<unk>` |
