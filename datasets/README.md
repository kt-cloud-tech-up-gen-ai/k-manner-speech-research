# Dataset Inventory

이 디렉터리는 한국어 억양·감정 평가 데이터의 출처, 이용 조건과 무결성 정보만
보관한다. 원본 음성과 배포 제한이 있는 row-level manifest는 포함하지 않는다.

전체 후보와 접근 상태는 [`registry.tsv`](registry.tsv)를 기준으로 관리한다.
실제로 수집한 주요 데이터셋은 별도 문서에서 사용 조건과 체크섬을 설명한다.

- [`hikia/`](hikia/)
- [`aihub-263/`](aihub-263/)
- [`aihub-286/`](aihub-286/)
- [`xpersona/`](xpersona/)

## 평가에 사용한 데이터

### Hi,KIA

- 원본: <https://zenodo.org/records/6989810>
- 라이선스: CC BY 4.0
- 원본 WAV/주석: 488개
- 완전 중복 1개 제거 후 실제 평가: 487개
- 조건: 8화자 leave-one-speaker-out
- 공개 파생 입력:
  `../research/emotion-recognition/studies/ser-model-benchmark/artifacts/inputs/hikia/`
- 원본 WAV 체크섬: `hikia/checksums/wav-sha256.txt`

### AI-Hub 286 감정 음성합성 데이터셋

- 보유 원본: WAV/전사 22,087쌍, 7감정, 약 37.4시간
- 실제 보조 평가: 5감정 균형·전사 중복 제거 100개
- 제한: 전문 여성 성우 1명으로 화자 일반화 평가 불가
- 배포 정책: AI-Hub 원본, 전사와 row-level manifest는 저장소에 포함하지 않음

### AI-Hub 263 감정 분류를 위한 대화 음성 데이터셋

- 한국어 자연 대화 WAV 43,991개, 메타데이터 43,991행
- 7감정, 5인 라벨, 상황·나이·성별 메타데이터
- 다화자·다문장 일반 한국어 감정 인식의 주 평가 후보
- 4차년도는 공식 ZIP/CSV 사이에 상호 불일치 ID가 16개씩 있어 manifest에 명시
- 음질 전수 감사 후 기본 사용 28,916개, 저품질 보류 15,072개, 준무음 제외 1개,
  clipping 검수 2개로 비파괴 분리
- 배포 정책: AI-Hub 원본, 메타데이터와 row-level manifest는 저장소에 포함하지 않음

## 감사 후 제외한 데이터

- AI-Hub 71631: metadata 27,533발화지만 추출 WAV가 6개뿐이고 segment 문제가 있어 제외
- Daje Korean TTS: 전체 합성 120개 중 감정·억양 대상 50개이나 subtype당 1개이고
  라이선스 표기가 불명확해 정식 순위에서 제외

전체 후보의 출처와 상태는 `registry.tsv`를 참고한다.
