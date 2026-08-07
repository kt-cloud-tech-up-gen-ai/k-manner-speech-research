# build-validated-diagrams 평가 보고서 — 2026-08-07

## 결론

프로젝트 로컬 공용 스킬 `build-validated-diagrams`를 구현했고 Codex와 Claude Code가 같은
정의를 읽도록 구성했다. 요구사항 원장, 최대 세 승인 게이트, 변경 범위별 게이트 무효화,
통제된 재생성, 실제 렌더 QA를 핵심 계약으로 삼았다.

Claude Code 전용 에이전트는 일반 서브에이전트로 자동 위임하지 않는다. 대신 독립적인 새
다이어그램 작업을 시작할 때 메인 세션으로 명시 선택하는 `diagram-specialist`를 제공한다.
기존 대화에 중요한 결정이 쌓였다면 공용 스킬을 현재 대화에서 직접 쓰는 것이 기본이다.

## 조사 범위와 근거

- Codex 프로젝트 스킬 원본: `.agents/skills/<name>/SKILL.md`
- Claude Code 프로젝트 스킬: `.claude/skills/<name>/SKILL.md`
- Claude Code 2.1.203 이상은 스킬 디렉터리 심볼릭 링크를 지원하며 현재 설치본은 2.1.223
- Claude Code는 Agent Skills 공개 규격을 따르지만 자체 frontmatter 확장도 지원
- 공용 `SKILL.md`에는 양쪽에서 안전한 `name`, `description`만 사용
- Claude Code 공식 지침상 왕복 대화와 여러 단계가 같은 문맥을 공유하는 작업은 메인
  대화가 적합하고, 자기완결적인 작업이나 출력 격리가 필요할 때 에이전트가 적합
- Claude 모델 별칭은 각 계열의 최신 허용 모델로 해석되므로 실제 실행 모델은 JSON의
  `canonicalModel`로 확인

공식 자료:

- [Claude Code skills](https://code.claude.com/docs/en/slash-commands)
- [Claude Code subagents](https://code.claude.com/docs/en/sub-agents)
- [Claude Code model configuration](https://code.claude.com/docs/en/model-config)
- [Claude Code CLI reference](https://code.claude.com/docs/en/cli-usage)
- [Codex skill guidance](https://learn.chatgpt.com/docs/build-skills.md)

## 구현 구조

```text
.agents/skills/build-validated-diagrams/          # 단일 원본
├── SKILL.md
├── agents/openai.yaml
└── references/
    ├── constraint-ledger.md
    └── review-packets.md

.claude/skills/build-validated-diagrams
  -> ../../.agents/skills/build-validated-diagrams

.claude/agents/diagram-specialist.md              # 선택형 Claude 어댑터
```

공용 스킬에는 Claude Code 전용 `context`, `agent`, `hooks`, 동적 셸 구문을 넣지 않았다.
Claude 전용 동작은 별도 에이전트 파일에만 두었다.

## 평가 방법

테스트는 읽기 전용으로 수행했다.

- Claude CLI 프롬프트는 첫 위치 인자로 전달
- `--permission-mode plan`과 `--no-session-persistence` 미사용
- 사용 도구는 `Read,Glob,Grep`으로 제한
- 데이터셋 원시 파일, row-level manifest, 개인정보, `.env`, 키를 전달하지 않음
- 모델은 사용자 요청에 맞춰 최신 family alias와 low effort 중심으로 제한
- 각 결과의 `is_error`, `duration_api_ms`, `total_cost_usd`, `canonicalModel` 확인

기능 판정 기준은 다음과 같다.

1. 스킬 탐색과 호출 성공
2. 적절한 모드·게이트 선택
3. 불명확한 V2 구성을 임의 발명하지 않음
4. 질문을 다섯 개 이하의 의미 결정으로 제한
5. 승인 전 파일이나 상세 레이아웃을 만들지 않음
6. 기존 조건의 폐기와 새 조건의 대체 관계를 기록
7. 변경 범위에 맞는 게이트 무효화와 patch/regenerate 판단
8. 문법 검사가 아닌 렌더 QA 계획 포함

## 성공한 Claude 모델 테스트

| 시험 | 요청 모델 / effort | 실제 모델 | 결과 | API 시간 | 비용 |
|---|---|---|---|---:|---:|
| 공용 스킬 탐색 smoke | Haiku / low 요청 | `claude-haiku-4-5` | Guided와 첫 질문을 정확히 반환 | 7.433s | $0.035114 |
| Gate 1, 스킬 단독 | Sonnet / low | `claude-sonnet-5` | 5개 핵심 질문, V2 발명 없음 | 17.529s | $0.149901 |
| Gate 1, 임시 에이전트 | Sonnet / low | `claude-sonnet-5` | 동일 계약을 3개 차단 질문으로 압축 | 22.425s | $0.096621 |
| 구조 충돌·수정 판단 | Opus / low | `claude-opus-5` | 대체 조건, 게이트, 국소 재생성, QA 모두 정확 | 38.465s | $0.258730 |
| 파일 기반 에이전트 최종 smoke | Haiku / low 요청 | `claude-haiku-4-5` | 스킬 자동 로드 후 Guided/Gate 1 반환 | 7.378s | $0.016585 |

Haiku 4.5는 공식 adaptive-effort 지원 표에 명시되지 않으므로 `--effort low`가 실제 추론
수준을 낮췄다고 해석하지 않는다. 이 행은 모델 별칭·스킬 탐색 호환성 시험이다.

Sonnet 짝비교는 두 조건 모두 기능 기준을 통과했다. 임시 에이전트는 질문을 5개에서 3개로
줄였고 한 표본에서 비용이 35.5% 낮았지만 API 시간은 27.9% 길었다. 단일 표본이므로 비용
절감률을 일반화하지 않고, 전용 에이전트 채택의 보조 근거로만 사용했다.

Opus는 다음을 모두 수행했다.

- `Public AI 외부` 조건을 삭제하지 않고 `superseded`로 보존
- 새 `Public AI 내부`, 단일 6꼭짓점 영역, 수평선(y 고정) 조건을 hard로 추가
- 의미·구조·시각 게이트를 필요한 범위에서 재개방
- 전체 SVG 재생성 대신 MLOps 영역과 인접 요소만 국소 재생성
- polygon 포함, 좌표, 이전본 diff, 실제 렌더 검수를 QA 계획에 포함

## Codex 전방 테스트

새 문맥의 Codex 서브에이전트에 스킬 경로와 다음 사용자 요청만 제공했다.

> 한국어 16:9 SVG로 V1/V2 비교도를 만들되 V1의 Gemini AI와 온디바이스 STT는 필수,
> V2는 미정이며 자율 진행.

결과는 자율 모드에서도 V2가 의미와 토폴로지를 바꾸는 차단 결정임을 인식했고, 파일을
만들지 않은 채 `TBD 표시`, `후보 제안`, `제작 보류`의 세 선택지만 요청했다. 의도한
정지 조건과 “발명 금지” 규칙을 통과했다.

## 에이전트 구현 중 발견한 문제와 수정

파일 기반 `diagram-specialist`의 초기 smoke에서 세 번의 학습성 실패가 있었다.

| 시도 | 결과 | 해석 및 조치 |
|---|---|---|
| 예산 상한 $0.05 | `budget_exhausted` | API 미도달이 아니라 상한이 너무 낮음. 기능 판정에서 제외 |
| `max-turns=1` | `max_turns` | 스킬 탐색이 별도 turn을 사용. 상한을 2로 조정 |
| `skills:` preload만 사용 | 스킬 위치를 찾지 못했다고 응답 | main-session agent 경로에서 자동 로드가 견고하지 않음 |
| `initialPrompt: /build-validated-diagrams` 추가 | 성공 | 스킬을 세션 시작 시 명시적으로 처리하도록 고정 |

최종 에이전트는 `skills:`와 `initialPrompt`를 함께 둔다. 모델과 effort는 고정하지 않고
호출 세션에서 선택한 값을 상속한다.

실패 시도를 포함한 Claude CLI 평가 총비용은 `$0.698010`이다.

## 전용 에이전트 결정

`diagram-specialist`를 **선택형 메인 세션 어댑터**로 생성했다.

채택 이유:

- 동일 Sonnet 조건에서 스킬 단독과 같은 의미적 정확성을 보임
- 질문 수를 줄여 사용자의 승인 부담을 낮춤
- 공용 스킬을 preload하며 별도 규칙 복제를 하지 않음
- `initialPrompt` 추가 후 파일 기반 탐색 smoke 통과

기본 또는 자동 서브에이전트로 만들지 않은 이유:

- 다이어그램 설계는 사용자 피드백과 이전 결정이 계속 누적되는 고문맥 작업
- 일반 서브에이전트는 부모 대화의 세부 결정을 자동으로 모두 받지 않음
- 별도 에이전트가 정본 SVG를 편집하면 동시 수정과 원장 버전 충돌 위험이 생김

권장 사용은 새 독립 작업에서 `claude --agent diagram-specialist`; 진행 중 대화에서는
`/build-validated-diagrams` 직접 호출이다.

## 구조 검증

- Claude Code 버전: `2.1.223`
- Claude 스킬 링크와 Codex 원본의 `realpath` 일치: 통과
- 공유 `SKILL.md` frontmatter에 `name`, `description`만 존재: Ruby YAML 검사 통과
- 빈 리소스·초기 템플릿 placeholder 잔존 검사: 통과
- Claude 직접 스킬 호출: 통과
- Claude 파일 기반 에이전트 호출: 최종 통과
- Codex 새 문맥 전방 테스트: 통과

공식 `quick_validate.py`는 시스템 Python과 Codex 번들 Python 모두 `PyYAML`이 없어 실행이
중단됐다. 새 의존성을 저장소에 설치하지 않고 Ruby 표준 YAML 파서와 실제 양쪽 런타임
호출로 대체 검증했다. 이는 환경 제한이며 skill frontmatter 파싱 실패는 아니다.

## 제한과 후속 검증

- 토큰 제한을 지키기 위해 실제 복잡한 SVG 생성·렌더의 반복 A/B 벤치마크는 수행하지
  않았다. 이번 평가는 요구사항 관리, 정지 조건, 구조 변경 판단, 런타임 탐색에 집중했다.
- 고정 브라우저·폰트·SVG bbox 검사기를 구성하지 않았으므로 실제 첫 사용에서 렌더 QA를
  반드시 확인해야 한다. 렌더러가 없으면 스킬은 완료를 주장하지 않도록 설계돼 있다.
- Sonnet 스킬/에이전트 비용 비교는 한 쌍뿐이므로 통계적 결론이 아니다.
- 심볼릭 링크는 macOS에서 검증했다. Windows clone은 `core.symlinks` 동작을 별도 확인해야 한다.
- Claude Code가 이미 실행 중인 상태에서 `.claude/skills`가 처음 생성됐다면 한 번 재시작해야 한다.

## 예상 효과와 관찰 지표

다음 다이어그램 작업에서 아래 신호를 확인한다.

- 첫 최종본 뒤의 구조 수정 횟수
- 사용자가 다시 지적한 이미 동결된 제약 수
- XML 유효성만 통과하고 시각 검수에서 실패한 횟수
- 국소 수정이 불필요한 전체 재생성으로 확대된 횟수
- 승인 게이트 외에 사용자 확인을 요청한 횟수

효과는 보장하지 않는다. 한 번의 실제 복잡한 작업이 끝난 뒤 원장·QA 결과와 수정 횟수를
검토해 스킬을 조정한다.

## 롤백

모든 변경은 프로젝트 로컬이며 전역 설정을 수정하지 않았다. 롤백하려면 다른 후속 편집이
없는지 확인한 뒤 다음 대상만 제거한다.

- `.agents/skills/build-validated-diagrams/`
- `.claude/skills/build-validated-diagrams` 심볼릭 링크
- `.claude/agents/diagram-specialist.md`
- `docs/ai-workflows/build-validated-diagrams.md`
- `reports/skill-evaluations/build-validated-diagrams-2026-08-07.md`

이미 커밋된 뒤라면 이 변경을 도입한 커밋만 `git revert`하는 편이 안전하다.
