# K-Manner Speech Research

한국어 발음·억양·감정 평가를 위한 조사 문서, 재현 가능한 벤치마크 코드,
공개 가능한 파생 입력과 평가 결과를 보관한다.

## 주요 결과

Hi,KIA 중복 제거 487개 발화를 8화자 leave-one-speaker-out으로 평가했다.

| 후보 | Accuracy | Macro-F1 | 단건 평균 지연 |
|---|---:|---:|---:|
| Acoustic logistic regression | 0.6776 | 0.6725 | 5.43 ms |
| Claude Fable 5 / low + prototype | 0.6550 | 0.6488 | 5.73 s |
| Codex GPT-5.6 Sol / medium + prototype | 0.6489 | 0.6447 | 6.19 s |
| Korean Wav2Vec2 + acoustic fusion | 0.6099 | 0.6080 | 75.7 ms |

세부 해석과 한계는
[`docs/evaluations/korean-emotion-model-benchmark-report-20260723.md`](docs/evaluations/korean-emotion-model-benchmark-report-20260723.md)에 있다.

## 구조

- `docs/research/`: 한국어 운율·감정 데이터셋 및 전달 적절성 조사
- `docs/evaluations/`: 평가 계획과 최종 보고서
- `benchmark/src/`: 음향 특징 추출 및 모델 벤치마크 코드
- `benchmark/data/`: 라벨·화자·경로를 제거한 공개 가능 모델 입력
- `benchmark/results/`: 요약 leaderboard와 최종 평가 산출물
- `data/`: 데이터셋 출처·라이선스·무결성 정보
- `scripts/`: 데이터 수집·변환 보조 스크립트

## 재현

Python 3.12와 `uv`를 사용한다.

```bash
cd benchmark
uv sync --locked
uv run pytest -q
```

원시 음성은 라이선스 조건에 따라 각 배포처에서 별도로 받아야 한다. 특히 AI-Hub
원본과 row-level manifest는 이 저장소에 포함하지 않는다. Hi,KIA 공개 입력의
item-set SHA-256은
`7b4ea6af2ac1568c682e8693177f788c68b7d545bc5a69c88fb3f62bcff3e1ba`다.
