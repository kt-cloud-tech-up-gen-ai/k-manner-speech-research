# Dataset Tools

데이터셋 다운로드, 변환과 로컬 manifest 생성을 위한 보조 도구다. 스크립트의 입력
및 출력 경로는 저장소 루트를 기준으로 하므로 루트에서 실행한다.

- `download_hikia.mjs`: Hi,KIA 배포 파일 다운로드 및 무결성 확인
- `convert_aihub_raw_to_wav.mjs`: AI-Hub 286 RAW PCM을 WAV로 변환
- `build_aihub_286_manifest.mjs`: AI-Hub 286 로컬 row-level manifest 생성
- `build_aihub_263_manifest.py`: AI-Hub 263 세 릴리스의 WAV와 CP949 메타데이터를
  검증하고 UTF-8 통합 manifest 생성
- `audit_aihub_263_audio_quality.py`: AI-Hub 263 WAV 음량·활성 구간·주기성·대역
  에너지·clipping 전수 검사 및 엄격/완화 manifest와 비파괴 검수 큐 생성

원본, 다운로드 파일과 row-level manifest는 Git에 포함하지 않는다.
