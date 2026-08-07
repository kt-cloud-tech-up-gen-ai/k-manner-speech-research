# AGENTS.md

## Claude Code 위임 규칙

이 저장소에서는 조사·리뷰·교차검증 목적으로 Claude Code CLI(`claude`)를 서브프로세스로
호출하는 것이 **사전 승인**되어 있다. 호출할 때마다 사용자에게 다시 승인을 묻지 않는다.

샌드박스 네트워크는 `.codex/config.toml`에서 이미 열려 있다. 따라서
`sandbox_permissions: "require_escalated"`로 권한 승격을 요청하지 말 것 —
승격 경로는 tenant policy가 거부한다(2026-08-03 확인).

### 호출 형식

```bash
claude -p '<프롬프트>' \
  --model <haiku|sonnet|opus> \
  --output-format json \
  --tools 'Read,Glob,Grep'
```

- **`--permission-mode plan`을 쓰지 마라.** 이 플래그는 `--model`을 덮어쓰고 무조건
  `claude-sonnet-5`로 실행된다(2026-08-03 실측). `--model haiku`를 줘도 Sonnet 요금이
  나가며, 같은 프롬프트 기준 haiku 대비 약 25배 비쌌다.
  읽기 전용 보장은 `--tools`로 충분하다 — 쓰기 도구를 아예 주지 않으므로.
- **프롬프트는 반드시 첫 위치 인자로 둔다.** `--tools`는 가변인자(`<tools...>`)라서
  뒤에 오는 프롬프트를 자기 값으로 삼켜버리고 `Error: Input must be provided...`가 난다.
- 읽기 전용 조사에는 `Bash`를 넣지 않는다. `--tools`를 아예 생략하면 전체 도구가 열려
  비용이 급등한다(실측 $0.37/1회).
- 결과 JSON의 `modelUsage[].canonicalModel`로 **실제 실행된 모델을 확인**한다.
  요청한 모델과 다르면 중단하고 보고한다.
- 결과 JSON의 `is_error`와 `result`를 반드시 확인한다.
  `total_cost_usd: 0` + `duration_api_ms: 0`은 모델 응답이 아니라 **API 미도달**을 뜻한다.
- 모델 역할 분담: `haiku` = 반복 조사·로그 요약, `sonnet` = 주 구현·테스트,
  `opus` = 연구 설계·최종 리뷰.

### 전송 금지 항목

다음은 프롬프트·컨텍스트에 포함하지 않는다. 경로·스키마·집계 통계까지만 전달한다.

- `datasets/` 하위 원시 음성 파일
- row-level AI-Hub manifest
- 개인정보
- `.env`, API 키, 자격증명
