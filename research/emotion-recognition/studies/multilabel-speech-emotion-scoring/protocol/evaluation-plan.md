# 평가 계획

soft score 주 지표는 class-macro Brier, 운영 판정은 macro-F2, 순위 성능은
macro-mAP다. AP·F2는 1표 ambiguous 셀을 mask하고 Brier는 모든 유효 soft target을
사용한다. 단순 accuracy와 exact-match는 주 지표로 쓰지 않는다.

baseline은 train prevalence, acoustic feature one-vs-rest logistic, frozen speech
encoder+sigmoid 순이다. 모든 통계·정규화·class weight는 train만 사용한다.

validation에서 precision 0.60을 만족하는 threshold 중 F2가 가장 큰 값을 감정별로
고른다. 값이 없으면 기준을 낮추지 않고 `threshold_infeasible`로 기록한다. 2026-08-04
독립 감사에서 퇴화 운영점이 확인되어, 예측 양성이 50개 미만이거나 precision이 해당
validation 감정 prevalence 이하인 threshold도 infeasible로 처리하는 보수적 규칙을
추가했다. prevalence 대비 우연한 미세 차이를 통과로 부르지 않도록 최소 precision
lift는 0.01로 고정한다. 이는 통과를 쉽게 만드는 완화가 아니라 기존 통과를 취소하는 protocol
amendment다. calibration,
threshold, aggregation, 후보를 모두 freeze한 후 각 test 항목을 정확히 한 번 예측한다.
test 결과는 후보 재선정에 사용하지 않는다.

soft-score 목표는 `class-macro Brier <= 0.95 x 동일 split의 best baseline Brier`다.
목표와 후보 선택 순서는 승인 계획의 6절을 그대로 따른다. 실제 인간 음성으로 상업
평가가 허용된 7감정 test가 없으면 연구 지표와 무관하게 commercial gate는 실패다.
