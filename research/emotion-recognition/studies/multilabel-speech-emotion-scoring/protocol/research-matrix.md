# 공식 자료 조사와 결정 gate

조회일은 2026-08-04이며 기계 검증 원장은
[`research-matrix.yaml`](research-matrix.yaml)이다. 각 evidence digest는 URL, 이용
조건 URL, 조회일, 근거 요약을 SHA-256으로 고정한 값이다.

| 항목 | 판정 | 근거와 결정 |
|---|---|---|
| AI-Hub 263 | 연구 제한 | [공식 페이지](https://aihub.or.kr/aihubdata/data/view.do?aihubDataSe=extrldata&dataSetSn=263)는 7감정·5인 라벨을 확인한다. [표준 정책](https://aihub.or.kr/intrcn/guid/usagepolicy.do?currMenu=151&topMenu=105)은 영리·비영리 R&D와 모델 학습을 허용하지만 원본 제3자 제공을 금지하고 상업 평가를 명시하지 않는다. |
| AI-Hub 286 | 연구 제한 | [공식 페이지](https://aihub.or.kr/aihubdata/data/view.do?dataSetSn=286)는 여성 성우 1인·7감정·16kHz를 확인한다. 단일 화자 통제 증강에만 사용한다. |
| Hi,KIA | 상업 호환 | [Zenodo 레코드](https://zenodo.org/records/6989810)의 488개·8-fold 데이터. 저장소 라이선스 원장대로 CC BY 4.0 귀속을 지키며 4감정 sanity에만 사용한다. |
| AI-Hub 71631 | 시간 후보·deferred | [공식 페이지](https://aihub.or.kr/aihubdata/data/view.do?dataSetSn=71631)는 발화 시작·끝과 감정 정도를 제공한다. 현재 샘플로 변화 파일 50개·감정별 timed positive 20개·누수 없는 split을 검증하지 못했다. |
| Google Cloud TTS | 조건부 호환 | [가격](https://cloud.google.com/text-to-speech/pricing)은 Standard $4/백만자, WaveNet $16/백만자이며, [data logging](https://docs.cloud.google.com/text-to-speech/docs/data-logging)은 고객 text/audio를 기록하지 않는다고 설명한다. 실제 pilot 전 billing·voice 약관을 다시 고정한다. |
| XLS-R 300M | 주 후보 | [공식 모델 카드](https://huggingface.co/facebook/wav2vec2-xls-r-300m)는 Apache-2.0, 128언어, 16kHz, classification fine-tuning, 1.27GB를 명시한다. |
| WavLM Base+ | 보조 후보 | [공식 카드](https://huggingface.co/microsoft/wavlm-base-plus)와 [MIT 원 라이선스](https://github.com/microsoft/unilm/blob/master/LICENSE). 378MB지만 영어 중심이다. |
| Whisper Small | 제외 | [공식 카드](https://huggingface.co/openai/whisper-small)가 주관적 classification을 부적절한 용도로 경고하므로 라이선스·한국어 지원과 무관하게 제외한다. |

## 고정 결정

- AI-Hub 263의 `0/1/2` 필드는 공식 공개 설명에서 의미를 검증하지 못했다.
  `emotion_intensity=null`과 deferred 사유를 반환한다.
- timeline은 `deferred: temporal emotion labels unavailable or ineligible`로 고정한다.
- 현재 여유 디스크 snapshot은 32,246,075,392 bytes다. XLS-R frozen 실험과
  WavLM은 20% model headroom과 추정 working set 기준을 통과하지만 100GiB 가정은
  충족하지 않는다. 대형 모델·중복 checkpoint 다운로드는 금지한다.

