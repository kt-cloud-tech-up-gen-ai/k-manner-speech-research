# K-Manner Speech Research

한국어 말하기 방식과 관련된 연구를 주제별로 관리하고, 조사 근거부터 재현 가능한
실험 코드와 결과까지 함께 보관하는 연구 저장소다.

## 연구 포트폴리오

| 주제 | 연구 | 상태 | 주요 산출물 |
|---|---|---|---|
| 감정 인식 | [한국어 운율·감정 데이터셋 조사](research/emotion-recognition/studies/prosody-emotion-dataset-survey/README.md) | 완료 | 데이터셋 조사 보고서 |
| 감정 인식 | [한국어 감정 음성 모델 벤치마크](research/emotion-recognition/studies/ser-model-benchmark/README.md) | 완료 | 코드, 공개 입력, 평가 결과 |
| 화용 적절성 | [맥락 기반 전달 태도 적절성](research/pragmatic-appropriateness/studies/contextual-delivery-appropriateness/README.md) | 완료 | 평가 모델 및 PoC 설계 |
| 화용 적절성 | [한국어 표현 피드백 모델 8종 벤치마크](research/pragmatic-appropriateness/studies/expression-feedback-model-benchmark/README.md) | 완료 | 평가 보고서, 지표, 데이터, 재현 코드 |
| 화용 적절성 | [한국어 맥락·감정 전달 대본 코퍼스](research/pragmatic-appropriateness/studies/contextual-delivery-script-corpus/README.md) | 진행 중 | 공개 라이선스 대본, TTS 계획, 감정 루브릭 |

기계가 읽을 수 있는 전체 목록은
[`research/registry.yaml`](research/registry.yaml)에 있다.

## 저장소 구조

- `research/`: 연구 주제와 개별 연구. 한 연구의 질문, 근거, 프로토콜, 코드,
  산출물을 같은 디렉터리에 둔다.
- `datasets/`: 연구와 독립적인 데이터셋 출처, 라이선스, 상태, 체크섬.
- `shared/`: 둘 이상의 연구에서 재사용되는 스키마, 분류 체계, 프로토콜, 코드.
- `tools/`: 데이터 수집·변환과 보고서 생성 같은 저장소 공통 도구.
- `templates/`: 새 연구를 시작할 때 사용하는 최소 문서 템플릿.
- `docs/`: 저장소 전체에 적용되는 용어, 연구 운영, 윤리·개인정보 원칙.

구조와 상태 관리 규칙은
[`docs/research-governance.md`](docs/research-governance.md)를 따른다.

## 새 연구 추가

1. 기존 주제라면 `research/<topic>/studies/<study-id>/`를 만들고, 새 주제라면
   먼저 `research/<topic>/README.md`를 만든다.
2. [`templates/study/`](templates/study/)의 `README.md`와 `study.yaml`을 복사해
   연구 질문, 범위, 상태와 산출물을 기록한다.
3. `research/registry.yaml`에 연구를 등록한다.
4. 데이터셋은 연구 디렉터리에 중복 등록하지 않고 `datasets/registry.tsv`의 ID로
   참조한다.
5. 코드나 프로토콜은 두 연구 이상에서 재사용될 때만 `shared/`로 승격한다.

## 감정 음성 벤치마크 재현

Python 3.12와 `uv`를 사용한다.

```bash
cd research/emotion-recognition/studies/ser-model-benchmark
uv sync --locked
uv run pytest -q
```

원시 음성은 라이선스 조건에 따라 각 배포처에서 별도로 받아야 한다. AI-Hub
원본과 배포 제한이 있는 row-level manifest는 저장소에 포함하지 않는다. 자세한
데이터 정책과 출처는 [`datasets/README.md`](datasets/README.md)를 참고한다.
