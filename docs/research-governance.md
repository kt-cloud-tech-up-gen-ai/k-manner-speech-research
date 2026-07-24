# Research Governance

## 연구 단위

모든 연구는 `research/<topic>/studies/<study-id>/`에 둔다. 조사, 프로토콜, 코드와
결과를 한 연구 안에 함께 두되, 원시 데이터셋과 실제 공용 자산은 분리한다.

각 연구에는 다음 두 파일이 필요하다.

- `README.md`: 사람이 읽는 목적, 범위, 산출물과 재현 안내
- `study.yaml`: ID, 주제, 상태, 질문, 데이터셋과 산출물 경로

루트의 `research/registry.yaml`에도 같은 연구를 등록한다.

## 상태

- `idea`: 질문만 제안된 상태
- `planned`: 범위와 검증 방법이 합의된 상태
- `active`: 조사 또는 실험이 진행 중인 상태
- `paused`: 재개 조건이 명시된 일시 중단 상태
- `completed`: 계획된 산출물과 검증이 완료된 상태
- `archived`: 더 이상 유지하지 않지만 기록을 보존하는 상태

## 경로와 이름

- 디렉터리는 의미가 유지되는 영문 kebab-case ID를 사용한다.
- 날짜와 상태는 파일명 대신 `study.yaml`에 기록한다.
- 반복 실험은 `runs/` 또는 `experiments/<experiment-id>/`로 구분한다.
- Git에 포함할 공개 입력과 결과는 연구의 `artifacts/`에 둔다.
- 원본 데이터와 배포 제한 manifest는 `datasets/` 아래의 무시된 로컬 경로에 둔다.

## 공용 자산

특정 연구를 위해 만든 자산은 먼저 그 연구 안에 둔다. 두 개 이상의 연구가 동일한
자산을 사용할 때 인터페이스와 버전을 정리한 뒤 `shared/`로 옮긴다.
