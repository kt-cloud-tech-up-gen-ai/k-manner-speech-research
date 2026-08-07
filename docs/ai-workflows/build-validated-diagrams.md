# 검증형 다이어그램 스킬 사용 설명서

`build-validated-diagrams`는 다이어그램 요구사항을 대화 기억이 아니라 제약 원장으로 관리하고,
구조 변경과 국소 수정을 구분하며, 실제 렌더 검수 전에는 완료라고 보고하지 않게 하는 공용
Agent Skill이다.

원본 스킬은 `.agents/skills/build-validated-diagrams/`에 있다. Claude Code는
`.claude/skills/build-validated-diagrams` 심볼릭 링크를 통해 같은 원본을 읽는다.

## 가장 빠른 시작

### Codex

프롬프트에 스킬 이름과 원하는 결과를 함께 적는다.

```text
$build-validated-diagrams 한국어 16:9 SVG로 현재와 목표 MLOps 구조를 비교해줘.
중요한 의미 결정만 확인받고, 픽셀 수준 선택은 스스로 처리해.
```

스킬 이름을 생략해도 관련 작업이면 자동으로 선택될 수 있지만, 중요한 다이어그램에서는
명시적으로 `$build-validated-diagrams`를 쓰는 편이 재현성이 높다.

### Claude Code — 현재 대화 문맥 유지

진행 중인 Claude Code 대화에 중요한 결정이 이미 쌓였다면 스킬을 직접 호출한다.

```text
/build-validated-diagrams 한국어 16:9 SVG로 현재와 목표 MLOps 구조를 비교해줘.
```

### Claude Code — 새 다이어그램 전용 세션

독립적인 새 작업이면 선택형 전용 에이전트를 메인 세션으로 실행할 수 있다.

```bash
claude --agent diagram-specialist --model sonnet --effort low
```

세션이 열리면 평소처럼 원하는 다이어그램을 설명한다. 에이전트가 스킬을 자동으로 먼저
불러온다. 이 방식은 새롭고 자기완결적인 다이어그램 작업에만 권장한다.

기존 대화에만 존재하는 결정이 많다면 전용 에이전트나 서브에이전트로 넘기지 말고 현재
대화에서 스킬을 직접 사용한다.

## 모드 선택

| 모드 | 사용 시점 | 사용자 개입 |
|---|---|---|
| `Guided` | 중요한 신규 다이어그램 | 의미, 구조, 최종 시안의 최대 3회 승인 |
| `Autonomous` | 요구사항이 충분히 명확하고 빠른 결과가 필요할 때 | 충돌·핵심 누락 같은 정지 조건에서만 응답 |
| `Repair` | 기존 SVG, Mermaid, PlantUML, Graphviz, draw.io 수정 | 변경으로 무효화된 게이트만 다시 확인 |

새 다이어그램의 기본값은 Guided, 기존 파일 수정의 기본값은 Repair다.

자율 진행을 원하면 다음처럼 명시한다.

```text
$build-validated-diagrams 자율 모드로 진행해. 의미나 토폴로지를 바꾸는 누락 결정이
아니면 묻지 말고 합리적인 가정을 원장에 기록해.
```

## 세 승인 게이트

1. **Gate 1 — 의미 계약**: 독자, 필수·제외 내용, 노드, 관계, 방향, 라벨, 출력 규격
2. **Gate 2 — 구조**: 그룹, 읽기 순서, 상대 배치, 여백, 연결선 레인
3. **Gate 3 — 렌더 시안**: 색, 글꼴, 줄바꿈, 간격, 화살표와 선 처리

승인할 때는 짧게 답하면 된다.

```text
Gate 1 승인
```

수정이 필요하면 같은 게이트를 유지한 채 결과 조건만 말한다.

```text
Gate 2 유지. 사용자는 좌측 고정, 외부 인프라는 우측 고정.
백엔드와 MLOps 사이의 여백을 더 확보해.
```

## 좋은 변경 요청 방식

### 국소 수정

```text
/build-validated-diagrams Repair 모드.
기존 동결 조건은 유지하고 TTS → 외부 API 연결선만 수평선(y 고정)으로 바꿔.
다른 노드 위치, 문구, 색상은 변경하지 마.
```

### 큰 구조 변경

```text
/build-validated-diagrams 이번 요청은 새 구조 베이스라인이다.
Public AI가 MLOps 외부라는 기존 조건은 폐기하고 내부 포함으로 대체한다.
MLOps는 두 사각형이 아니라 꼭짓점 6개의 단일 폐곡선이어야 한다.
무효화되는 게이트와 영향 범위를 먼저 보고한 뒤 재배치해.
```

### 모호한 공간 지시 피하기

- `수평`: y 좌표 고정
- `수직`: x 좌표 고정
- `조금 떨어뜨려`: 최소 간격이나 다른 요소와 겹치지 않는 조건을 함께 제시
- `fit`: 최소 글자 크기, 패딩, 줄바꿈 허용 여부를 결과 조건으로 제시

정확한 픽셀값을 모르면 직접 정하지 않아도 된다. “최소 글자 크기와 패딩 기준을 먼저
정하고 전체에 일관 적용”처럼 에이전트가 시스템을 정하도록 맡긴다.

## 제약 원장과 산출물

짧은 작업에서는 제약 원장이 답변 안에 나타난다. 여러 턴에 걸치거나 다른 에이전트에
넘길 작업이면, 파일 쓰기가 허용된 범위에서 정본 소스 옆에 원장 파일을 둔다.

원장은 다음을 추적한다.

- 사용자 요구, 소스 사실, 에이전트 가정
- hard constraint, preference, assumption
- 승인·동결·폐기된 조건
- 어떤 새 조건이 이전 조건을 대체했는지
- 게이트 상태, 변경 이력, 렌더 QA 결과

구조 변경 시에는 이전 승인본과 원장을 보존하고, 폐기되지 않은 모든 조건을 새 배치에
다시 적용한다.

## 완료 보고를 받아들이는 기준

최종 보고에는 실제로 검사한 렌더 크기와 다음 결과가 포함되어야 한다.

- 필수·제외 콘텐츠
- 노드, 관계, 방향, 라벨, 범례
- 겹침, 잘림, 크롭, 안전영역 이탈
- 계층, 정렬, 간격, 연결선 교차
- 목표 크기에서 글자 가독성과 한글 글리프
- 색상·폰트·아이콘·선 두께 일관성
- 캔버스, 비율, 파일 형식, 열기 성공
- 모든 동결 hard constraint

`SVG/XML 문법 유효`만으로는 완료가 아니다. 사용할 수 있는 렌더러가 없어 육안 검수를
못 했다면 스킬은 완료 대신 `visual QA unavailable`을 보고해야 한다.

## 모델 선택 권장값

- **Haiku**: 스킬 탐색 확인, 짧은 원장 정리, 단순 QA 요약
- **Sonnet + low**: 신규 다이어그램과 대부분의 수정 작업 기본값
- **Sonnet + medium**: 복잡한 다중 레인·연결선 또는 긴 소스 기반 작업
- **Opus + low**: 승인 후 큰 구조 변경, 상충 제약 조정, 최종 고난도 리뷰

별칭은 Claude Code에서 해당 계열의 최신 허용 모델로 해석된다. 조직의 모델 허용 목록이나
공급자에 따라 실제 모델이 다를 수 있으므로 자동화 테스트에서는 결과 JSON의
`modelUsage[].canonicalModel`을 확인한다.

## 문제 해결

### Claude Code에서 `/build-validated-diagrams`가 보이지 않음

이번 저장소에 `.claude/skills`가 새로 생긴 뒤 이미 실행 중이던 세션이라면 Claude Code를
한 번 재시작한다. Claude Code 2.1.203 이상이 필요하며 현재 검증 버전은 2.1.223이다.

### `diagram-specialist`를 찾지 못함

저장소 루트에서 Claude Code를 시작했는지 확인하고 세션을 재시작한다. 직접 스킬 호출은
항상 대안으로 사용할 수 있다.

```text
/build-validated-diagrams ...
```

### 시각 검수를 완료하지 못함

SVG나 다이어그램을 실제로 렌더할 수 있는 브라우저·뷰어가 있는 환경으로 옮기거나,
검수 가능한 표면에서 다시 실행한다. 렌더를 보지 않은 결과를 최종 승인하지 않는다.

### Windows 체크아웃

현재 구성은 프로젝트 내부 상대 심볼릭 링크를 사용하며 macOS에서 검증했다. Windows에서
Git의 심볼릭 링크 지원이 꺼져 있으면 링크가 일반 파일로 체크아웃될 수 있다. 그 경우
`core.symlinks`와 개발자 모드를 확인하거나, 두 경로를 동기화하는 생성 방식으로 전환한다.

## 관련 파일

- 공용 스킬: `.agents/skills/build-validated-diagrams/SKILL.md`
- 제약 원장 템플릿: `.agents/skills/build-validated-diagrams/references/constraint-ledger.md`
- 승인·최종 보고 템플릿: `.agents/skills/build-validated-diagrams/references/review-packets.md`
- Claude Code 연결: `.claude/skills/build-validated-diagrams`
- 선택형 Claude 에이전트: `.claude/agents/diagram-specialist.md`
- 평가 보고서: `reports/skill-evaluations/build-validated-diagrams-2026-08-07.md`
