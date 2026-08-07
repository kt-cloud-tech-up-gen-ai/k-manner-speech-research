# AI-Hub 263 감정 분류를 위한 대화 음성 데이터셋

- 데이터셋 ID: `AIHub_Conversation_Emotion_Classification`
- 원본: <https://aihub.or.kr/aihubdata/data/view.do?aihubDataSe=extrldata&dataSetSn=263>
- 이용 조건: AI-Hub 이용 약관
- 보유 원본: 한국어 대화 WAV 43,991개, 메타데이터 43,991행
- 릴리스: 4차년도 14,606건, 5차년도 10,011건, 5차년도 2차 19,374건
- 음성 포맷: PCM WAV, 16bit, 48kHz
- 라벨: 7감정, 평가자 5명의 감정·강도, 상황 감정, 나이, 성별

원본 ZIP, WAV, CP949 CSV와 row-level UTF-8 manifest는 AI-Hub 이용 조건에 따라
Git에 포함하지 않는다. 로컬 파일은 다음 구조로 관리한다.

```text
datasets/downloads/aihub_263_conversation_emotion/
datasets/raw/aihub_263_conversation_emotion/
datasets/manifests/aihub_263_conversation_emotion/
datasets/manifests/aihub_263_conversation_emotion.tsv
datasets/manifests/aihub_263_conversation_emotion.summary.json
```

4차년도 배포 XLSX도
`datasets/manifests/aihub_263_conversation_emotion/release_4.original.xlsx`로
원본 보존한다. 이 파일은 단일 시트 `A1:O14607`(헤더 포함)이며 CSV와 같은 15개
열을 가진다.

통합 manifest는 저장소 루트에서 다음 명령으로 재생성한다.

```bash
python3 tools/datasets/build_aihub_263_manifest.py
```

## 음질 감사

43,991개 WAV를 음량, 활성 음성 시간, 주기성, 주파수 대역 에너지와 클리핑으로
전수 검사했다. 기본 청취·연구 입력은 엄격 필터 manifest를 사용한다.

- 기본 사용(`keep`): 28,916개
- 저품질 보류(`low_quality`): 15,072개
- 자동 제외(`exclude`): 1개 — RMS -78.856 dBFS, peak -61.061 dBFS 준무음
- 사람 검수(`review`): 2개 — 1% 이상 sample이 full scale인 심한 clipping

```text
datasets/manifests/aihub_263_audio_quality.tsv
datasets/manifests/aihub_263_audio_quality.summary.json
datasets/manifests/aihub_263_conversation_emotion.filtered.tsv  # keep만
datasets/manifests/aihub_263_conversation_emotion.relaxed.tsv   # 명백한 실패만 제외
datasets/raw/aihub_263_conversation_emotion/_quality_review/
```

`low_quality`는 RMS -38 dBFS 미만이거나 활성 오디오가 0.45초 미만인 파일이다.
낮은 음량의 음성을 바람 소리로 단정할 수 없으므로 삭제하지 않으며, 엄격
manifest에서만 제외한다. `_quality_review/low_quality_sample/`에는 릴리스별 음량
분포에서 고른 20개씩, 총 60개의 비파괴 symlink만 둔다.

엄격 필터의 단일 다수결 감정별 유지율은 angry 73.1%, disgust 60.0%, fear
64.8%, happiness 52.5%, neutral 59.4%, sadness 70.3%, surprise 62.0%다. 품질 필터가
감정 분포와 독립적이지 않으므로 모델 평가에서는 class balancing이나 층화
sampling 없이 원본 대비 성능 향상으로 해석하지 않는다.

재분석과 판정 기준 조정은 다음 명령으로 수행한다. 두 번째 명령은 WAV를 다시
읽지 않고 기존 지표를 재사용한다.

```bash
python3 tools/datasets/audit_aihub_263_audio_quality.py
python3 tools/datasets/audit_aihub_263_audio_quality.py --reuse-metrics
```

다운로드된 `5차년도.zip`은 중앙 디렉터리 오프셋이 손상되어 원본을
`quarantine/release_5.original-corrupt.zip`에 보존했다. `zip -FF`로 복구한
`release_5.zip`에서 CSV와 일치하는 10,011개 WAV를 추출했다.

4차년도 공식 ZIP과 CSV는 각각 14,606건이지만 ID 집합이 완전히 같지는 않다.
CSV에만 있는 ID 16개와 WAV에만 있는 ID 16개가 있다. 통합 manifest는 모든
WAV를 한 행씩 보존하고, WAV에 대응하는 CSV 행이 없으면
`metadata_available=false` 및 빈 라벨로 기록한다. CSV에만 있는 ID는 summary
JSON의 `metadata_without_audio`에 기록한다. 두 집합을 추측으로 연결하지 않는다.

아카이브와 원본 메타데이터 체크섬은 각각
[`checksums/archives-sha256.txt`](checksums/archives-sha256.txt),
[`checksums/metadata-sha256.txt`](checksums/metadata-sha256.txt)에 기록한다.
5차년도 체크섬 중 `release_5.zip`은 복구본의 값이며, 손상 원본은 별도 격리
항목으로 구분했다.
