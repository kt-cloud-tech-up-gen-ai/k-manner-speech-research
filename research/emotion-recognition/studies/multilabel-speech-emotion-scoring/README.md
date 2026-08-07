# 한국어 음성 7감정 멀티라벨 점수화

한국어 원시 음성만 입력받아 `anger`, `sadness`, `neutral`, `happiness`, `fear`,
`disgust`, `surprise`의 독립 점수와 감정별 판정을 만드는 연구·서버 프로토타입이다.
STT, 전사, 대화 맥락은 모델 입력에 포함하지 않는다.

## 현재 판정

`research-complete/model-not-approved`

데이터 계약, 3-fold release holdout, acoustic baseline, 전체 파일 windowing, API,
암호화 보관·삭제, 상업 계보 차단은 구현한다. 다만 locked test는 후보와 threshold가
freeze된 후 한 번만 실행해야 하며, 상업 평가가 허용된 7감정 실제 인간 음성 test와
신규 4인 라벨이 아직 없다. 이 조건이 해소되기 전에는 출시 승인을 만들지 않는다.

검증 지표 gate 자체도 실패했다. acoustic 후보의 class-macro Brier는 세 fold 모두
prevalence baseline보다 **+213%~+270%**, frozen WavLM-conv 후보도
**+182%~+215%** 나쁘다. 어느 fold에서도 일곱 감정 전부에 대해 비퇴화 precision
0.60 threshold를 확보하지 못했다.
따라서 외부 입력이 확보되더라도 현재 두 후보는 승격 대상이 아니다. 검증 fold는
43,974개 valid pool 전체를 층화 없이 사용하며, 15,069개(34.3%)가 low quality로
표시돼 있다. clean-audio subgroup 성능은 측정하지 않았다.

## 재현

```bash
env UV_CACHE_DIR=/private/tmp/k-manner-uv-cache uv sync --locked
env UV_CACHE_DIR=/private/tmp/k-manner-uv-cache uv run pytest -q
```

private 데이터 산출물은 `artifacts/manifests/`에만 생성되며 Git에서 제외된다.

```bash
env UV_CACHE_DIR=/private/tmp/k-manner-uv-cache uv run python -m k_manner_emotion.prepare \
  --manifest ../../../../datasets/manifests/aihub_263_conversation_emotion.relaxed.tsv \
  --audio-root ../../../../datasets/raw/aihub_263_conversation_emotion \
  --private-dir artifacts/manifests \
  --public-summary artifacts/results/aihub263-data-contract-summary.json
```

## 문서

- [공식 조사 matrix](protocol/research-matrix.md)
- [데이터 계약](protocol/data-contract.md)
- [라벨링 가이드](protocol/labeling-guide.md)
- [평가 계획](protocol/evaluation-plan.md)
- [API 계약](protocol/api-contract.md)
- [베이스라인 보고서](reports/baseline-report.md)
- [부하·보관·보안 보고서](reports/load-retention-security.md)
- [상업 준비도](reports/commercial-readiness.md)
- [최종 보고서](reports/final-report.md)
