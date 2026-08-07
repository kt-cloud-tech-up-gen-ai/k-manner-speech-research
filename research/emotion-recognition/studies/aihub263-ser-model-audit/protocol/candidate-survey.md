# 공개 SER 모델 후보 조사 (T3)

조사일 2026-08-07. Hugging Face Hub `list_models` 로 8개 질의(`speech emotion`, `emotion recognition`,
`ser`, `korean emotion`, `emotion2vec`, `audio emotion`, `multilingual emotion`, `sentiment speech`)를
`audio-classification` 필터와 전체 검색 양쪽으로 돌려 **205개** 후보 풀을 만들고,
`model_info` + `config.json` 으로 라이선스·라벨공간·최종갱신일을 개별 확인했다.
다운로드 수·갱신일은 조사 시점 실측값이다.

## 선정 기준

| 코드 | 기준 |
|---|---|
| (a) | 한국어 또는 다국어 음성 지원 |
| (b) | 7감정(anger/disgust/fear/happiness/neutral/sadness/surprise) 매핑 가능 |
| (c) | 최근 12개월 내 공개/갱신 (≥ 2025-08-07) |
| (d) | 상업/연구 이용 허용 라이선스 (불명 `null` 또는 non-commercial 제한은 실격) |

## 기준 충돌과 완화 결정 (사용자 승인)

**4개 기준을 동시에 만족하는 모델은 실질적으로 존재하지 않는다.**

- (a) 한국어/다국어 SER 공개 체크포인트 자체가 희소하다. 한국어 전용은 `jungjongho` 2종(2022년)뿐이고
  라벨이 5~6개라 disgust 를 표현하지 못한다.
- (c) 를 엄격 적용하면 오픈 SER 의 실질적 최고 수준(`emotion2vec_plus_large`,
  `3loi/SER-Odyssey-Baseline-WavLM-Categorical`)이 전부 탈락하고,
  다운로드 0~30회 수준의 개인 파인튜닝만 남는다.

사용자 결정: **하이브리드**. (c)·(a) 를 완화하되 완화 사유를 항목별로 기록한다.
`emotion2vec` 계열은 라이선스 `other` 의 실제 조항을 확인해 연구 이용 허용이 확인될 때만 채택한다.
→ 확인 완료(아래 참조)하여 채택했다. 따라서 대체안 `speechbrain/emotion-recognition-wav2vec2-IEMOCAP`
은 사용하지 않는다.

### emotion2vec 라이선스 실사

`license: other` / `license_name: model-license` /
`license_link: https://github.com/alibaba-damo-academy/FunASR`.
실제 조항은 **FunASR Model Open Source License Agreement v1.1**(Alibaba Group)이다.

> 2.1 License — You are free to use, copy, modify, and share [FunASR Software] under the terms of this agreement.
> 2.2 Restrictions — you must attribute the source and author information and retain relevant model names.

non-commercial 제한이 없고 출처 표기 의무만 있다. 연구 이용 허용이 명시적으로 확인되므로 기준 (d) 통과로 판정한다.
리포트에 출처와 모델명을 표기한다.

## 후보표

`selected` 는 최종 5개. `(c)*` 는 완화 적용 항목.

| # | repo_id | (a) | (b) | (c) | (d) | 갱신일 | DL | 라벨공간 | selected |
|---|---|---|---|---|---|---|---|---|---|
| 1 | [firdhokk/speech-emotion-recognition-with-openai-whisper-large-v3](https://huggingface.co/firdhokk/speech-emotion-recognition-with-openai-whisper-large-v3) | ✗ 영어 | ✓ 7라벨 정확 일치 | ✓ 2025-11-01 | ✓ apache-2.0 | 2025-11-01 | 2,779 | angry/disgust/fearful/happy/neutral/sad/surprised | **true** |
| 2 | [Discidius/Speech-Emotion-Classification](https://huggingface.co/Discidius/Speech-Emotion-Classification) | ✗ 영어 | ✓ 8라벨(CREMA-D) | ✓ 2026-04-08 | ✓ apache-2.0 | 2026-04-08 | 293 | ANG/CAL/DIS/FEA/HAP/NEU/SAD/SUR | **true** |
| 3 | [Dpngtm/wav2vec2-emotion-recognition](https://huggingface.co/Dpngtm/wav2vec2-emotion-recognition) | ✗ 영어 | △ neutral 없음(calm 만) | ✓ 2026-01-20 | ✓ mit | 2026-01-20 | 53,294 | angry/calm/disgust/fearful/happy/sad/surprised | **true** |
| 4 | [3loi/SER-Odyssey-Baseline-WavLM-Categorical](https://huggingface.co/3loi/SER-Odyssey-Baseline-WavLM-Categorical) | ✗ 영어 | ✓ 8라벨(7 전부 포함) | **✗ 2024-06-12** `(c)*` | ✓ mit | 2024-06-12 | 396 | Angry/Sad/Happy/Surprise/Fear/Disgust/Contempt/Neutral | **true** |
| 5 | [emotion2vec/emotion2vec_plus_large](https://huggingface.co/emotion2vec/emotion2vec_plus_large) | ✓ 다국어 | ✓ 8라벨(7 전부 포함) | **✗ 2024-06-24** `(c)*` | ✓ FunASR Model License(실사 완료) | 2024-06-24 | 1,006 | angry/disgusted/fearful/happy/neutral/other/sad/surprised | **true** |
| 6 | [emotion2vec/emotion2vec_plus_base](https://huggingface.co/emotion2vec/emotion2vec_plus_base) | ✓ 다국어 | ✓ 동일 | ✗ 2024-06-24 | ✓ 동일 | 2024-06-24 | 1,062 | 위와 동일 | false — large 와 동일 계열, 대표 1종만 채택 |
| 7 | [speechbrain/emotion-recognition-wav2vec2-IEMOCAP](https://huggingface.co/speechbrain/emotion-recognition-wav2vec2-IEMOCAP) | ✗ 영어 | ✗ 4라벨(ang/hap/sad/neu) | ✗ 2024-07-23 | ✓ apache-2.0 | 2024-07-23 | 48,615 | 4-class | false — (b) 미달, disgust/fear/surprise 표현 불가 |
| 8 | [jungjongho/wav2vec2-xlsr-korean-speech-emotion-recognition2_data_rebalance](https://huggingface.co/jungjongho/wav2vec2-xlsr-korean-speech-emotion-recognition2_data_rebalance) | ✓ **한국어** | ✗ 6라벨, disgust 없음 | ✗ 2022-08-25 | ✓ apache-2.0 | 2022-08-25 | 80 | 기쁨/당황/분노/불안/슬픔/중립 | false — (b)(c) 미달. 유일한 한국어 후보라 한계로 리포트에 명시 |
| 9 | [jungjongho/wav2vec2-xlsr-korean-speech-emotion-recognition](https://huggingface.co/jungjongho/wav2vec2-xlsr-korean-speech-emotion-recognition) | ✓ 한국어 | ✗ 5라벨 | ✗ 2022-08-13 | ✓ apache-2.0 | 2022-08-13 | 51 | 기쁨/당황/분노/불안/슬픔 | false — (b)(c) 미달 |
| 10 | [ehcalabres/wav2vec2-lg-xlsr-en-speech-emotion-recognition](https://huggingface.co/ehcalabres/wav2vec2-lg-xlsr-en-speech-emotion-recognition) | ✗ 영어 | ✓ 8라벨 | ✗ 2024-10-24 | ✓ apache-2.0 | 2024-10-24 | 12,017 | angry/calm/disgust/fearful/happy/neutral/sad/surprised | false — RAVDESS 연기음성 과적합, #1/#3 과 계열 중복 |
| 11 | [xbgoose/hubert-large-speech-emotion-recognition-russian-dusha-finetuned](https://huggingface.co/xbgoose/hubert-large-speech-emotion-recognition-russian-dusha-finetuned) | ✗ 러시아어 | ✗ 5라벨(positive/other 포함) | ✗ 2024-04-26 | ✓ apache-2.0 | 2024-04-26 | 242,806 | neutral/angry/positive/sad/other | false — (a)(b)(c) 미달 |
| 12 | [firdhokk/speech-emotion-recognition-with-facebook-wav2vec2-large-xlsr-53](https://huggingface.co/firdhokk/speech-emotion-recognition-with-facebook-wav2vec2-large-xlsr-53) | ✗ 영어 | ✓ 7라벨 | ✗ 2024-12-15 | ✓ apache-2.0 | 2024-12-15 | 474 | #1 과 동일 | false — #1 과 동일 저자·동일 라벨, 백본만 다름 |
| 13 | [alokik29/audio-emotion-ast](https://huggingface.co/alokik29/audio-emotion-ast) | ✗ | ✓ 8라벨 | ✓ 2026-07-27 | **✗ null** | 2026-07-27 | 26 | RAVDESS 8-class | false — **(d) 실격**, 라이선스 미표기 |
| 14 | [mlx-community/emotion2vec-plus-large-mlx](https://huggingface.co/mlx-community/emotion2vec-plus-large-mlx) | ✓ 다국어 | ✓ | ✓ 2026-06-10 | △ other(동일 FunASR) | 2026-06-10 | 0 | #5 와 동일 | false — #5 의 MLX 재배포. 원본 채택 |
| 15 | [prithivMLmods/Speech-Emotion-Classification](https://huggingface.co/prithivMLmods/Speech-Emotion-Classification) | ✗ 영어 | ✓ 8라벨 | ✗ 2025-06-01 | ✓ apache-2.0 | 2025-06-01 | 405 | #2 와 동일 | false — #2 와 라벨·데이터 동일 계열 |
| 16 | [onnx-community/wav2vec2-emotion-recognition-ONNX](https://huggingface.co/onnx-community/wav2vec2-emotion-recognition-ONNX) | ✗ 영어 | △ neutral 없음 | ✓ 2026-04-24 | ✓ mit | 2026-04-24 | 206 | #3 와 동일 | false — #3 의 ONNX 재배포 |
| 17 | [CAiRE/SER-wav2vec2-large-xlsr-53-eng-zho-all-age](https://huggingface.co/CAiRE/SER-wav2vec2-large-xlsr-53-eng-zho-all-age) | ✓ en+zh | ✗ `LABEL_0..12` 의미 미공개 | ✗ 2023-06-27 | ✓ cc-by-sa-4.0 | 2023-06-27 | 92 | 익명 13-class | false — 라벨 의미 불명이라 매핑 불가 |
| 18 | [MIbrahimAI/Wav2Vec-SER](https://huggingface.co/MIbrahimAI/Wav2Vec-SER) | ✗ | ✗ 콜센터 태도 라벨 | ✓ 2026-07-28 | ✓ apache-2.0 | 2026-07-28 | 77 | annoyed/cooperative/hesitant/neutral/uncomfortable | false — 라벨 공간이 감정이 아님 |

## 선정 5개와 완화 근거

| repo_id | 완화 기준 | 근거 |
|---|---|---|
| `firdhokk/speech-emotion-recognition-with-openai-whisper-large-v3` | (a) | 7감정이 gold 라벨과 1:1 대응하는 유일한 최근 모델. 다국어 백본(Whisper large-v3) 위 파인튜닝이라 한국어 음향 입력 자체는 처리된다 |
| `Discidius/Speech-Emotion-Classification` | (a) | 최근 갱신 + 8라벨 커버리지. CREMA-D 계열 대표 |
| `Dpngtm/wav2vec2-emotion-recognition` | (a) | 최근 갱신 + 최다 다운로드(53K)의 최신 SER. `neutral` 부재는 `label-mapping.md` 에서 `calm`→`neutral` 매핑 여부를 명시 판정 |
| `3loi/SER-Odyssey-Baseline-WavLM-Categorical` | (a), (c) | MSP-Podcast Odyssey 챌린지 베이스라인. 7감정 전부 + `Contempt` 를 갖는 공개 SER 중 라벨 커버리지가 가장 넓다. MIT |
| `emotion2vec/emotion2vec_plus_large` | (a), (c) | 유일하게 다국어를 표방하는 대형 SER 기반모델. 라벨 8종이 7감정을 전부 덮는다. 라이선스 실사 완료 |

## 알려진 편향

선정 5개 중 4개가 **영어 전용** 파인튜닝이다. 본 감사는 한국어 음성을 입력하므로,
낮은 성능이 관측될 경우 그것이 모델 역량 부족인지 **언어 불일치(cross-lingual transfer 실패)**인지
구분되지 않는다. 이 교란은 제거할 수 없으며, 최종 리포트에 한계로 명시한다.
`emotion2vec_plus_large`(다국어)와의 격차가 이 교란의 크기를 간접 지시한다.

또한 4개가 RAVDESS/CREMA-D 등 **연기 음성(acted)** 으로 학습됐다. AI-Hub 263 은 자연 발화이므로
도메인 격차 역시 교란 요인이다.
