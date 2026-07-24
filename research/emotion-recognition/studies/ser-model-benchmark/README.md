# 한국어 감정 음성 모델 벤치마크

한국어 음성 감정 인식 후보를 공통 표현 트랙과 원시 음성 트랙으로 비교한 재현 가능
벤치마크다. Hi,KIA 중복 제거 487개 발화를 8화자 leave-one-speaker-out으로
평가했다.

| 후보 | Accuracy | Macro-F1 | 단건 평균 지연 |
|---|---:|---:|---:|
| Acoustic logistic regression | 0.6776 | 0.6725 | 5.43 ms |
| Claude Fable 5 / low + prototype | 0.6550 | 0.6488 | 5.73 s |
| Codex GPT-5.6 Sol / medium + prototype | 0.6489 | 0.6447 | 6.19 s |
| Korean Wav2Vec2 + acoustic fusion | 0.6099 | 0.6080 | 75.7 ms |

## 산출물

- 연구 메타데이터: [`study.yaml`](study.yaml)
- 평가 계획: [`protocol/evaluation-plan.md`](protocol/evaluation-plan.md)
- 최종 보고서: [`reports/final-report.md`](reports/final-report.md)
- 공개 가능 모델 입력: [`artifacts/inputs/`](artifacts/inputs/)
- 최종 평가 결과: [`artifacts/results/`](artifacts/results/)
- 코드와 테스트: `src/`, `tests/`

## 재현

Python 3.12와 `uv`를 사용한다.

```bash
uv sync --locked
uv run pytest -q
```

원시 음성은 저장소에 포함하지 않는다. 출처와 이용 조건은
[`../../../../datasets/README.md`](../../../../datasets/README.md)를 참고한다.
