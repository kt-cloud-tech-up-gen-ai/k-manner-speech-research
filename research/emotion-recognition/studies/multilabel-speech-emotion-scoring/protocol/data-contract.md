# 데이터 계약 v1.0.0

감정 순서는 `anger, sadness, neutral, happiness, fear, disgust, surprise`로 고정한다.
점수는 독립 sigmoid이고 합이 1일 필요가 없다. `neutral`도 다른 감정과 동시에
선택될 수 있다.

AI-Hub 263은 정확히 5인의 단일 선택을 one-hot 평균한다. 신규 사람 평가는 정확히
4인의 복수선택을 multi-hot 평균한다. 두 패널을 하나의 9인 gold로 합치지 않는다.

감정별 raw vote가 0이면 negative, 1이면 ambiguous, 2 이상이면 positive다.
ambiguous 셀은 AP·F2에서 mask하지만 Brier의 soft target에는 포함한다. 평가자 수,
감정 라벨, 필수 필드가 잘못된 항목은 0으로 보정하지 않고 quarantine한다.

강도 `0/1/2`의 공식 의미가 검증되지 않았으므로 v1.0.0은 presence만 제공한다.
강도 raw 필드는 보존할 수 있지만 학습 target이나 API 값으로 변환하지 않는다.

## split

AI-Hub 263의 `release_4`, `release_5`, `release_5_2`를 번갈아 test로 두는 3-fold다.
test release와 정규화 전사가 같은 다른 release 항목은 train/validation에서 제거한다.
나머지는 전사 group 단위 seed 42의 80/20 train/validation이며 synthetic은 train-only다.
ID, release 간 audio checksum, 전사 group overlap은 fail-fast다.

private JSONL에는 row ID, 전사, 음성 경로, vote, split을 보관한다. Git에는 카운트와
digest만 커밋한다. AI-Hub 원음·row-level manifest·모델 weight는 Git에 넣지 않는다.

