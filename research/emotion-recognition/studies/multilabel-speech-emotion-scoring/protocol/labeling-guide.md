# 신규 4인 인간 라벨링 가이드

각 평가자는 음성을 독립적으로 듣고 7감정을 0개 이상 복수 선택한다. 전사, 대화 맥락,
다른 평가자의 선택, AI 예측은 보지 않는다. 감정이 드러나지 않으면 아무 감정도
선택하지 않아도 되며, `neutral`과 다른 감정의 동시 선택도 허용한다.

각 항목은 동일한 고정 평가자 4명이 모두 완료해야 공식 평가에 포함된다. 누락 응답은
대체하거나 평균 분모를 줄이지 않고 quarantine한다. 강도 입력 UI는 공식 행동 기준과
척도가 별도 승인될 때까지 비활성화한다.

AI 보조 평가는 인간 파일과 분리해 provider, requested/canonical model, revision,
날짜, input modality, prompt digest, score를 기록한다. 원시 음성을 Claude Code
프롬프트로 보내지 않으며 AI 점수는 human mean에 합치지 않는다.

