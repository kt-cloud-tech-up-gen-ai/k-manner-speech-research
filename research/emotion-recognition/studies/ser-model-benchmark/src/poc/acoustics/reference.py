"""원어민 참조 통계. 음향 수치를 판정 가능하게 만드는 기준선.

**왜 필요한가** (B안 v1 실측): 파이프라인이 "발화 속도 2.89 음절/초"를
받아도 그것이 빠른지 느린지 알 수 없어 운율 축 ρ 가 0.08 로 사실상 신호가
없었다. 사람도 기준 없이는 못 한다.

**출처와 누출 방지**: train 분할의 clean 발화 6건에서 산출했다. holdout 은
보지 않았다. 정답 라벨을 본 것이 아니라 "원어민 수준 발화가 어떤 음향
분포를 갖는가"를 본 것이며, 이는 실제 제품이 참조 녹음으로 확보하는 것과
같은 종류의 정보다.

**한계**: 단일 TTS 음성(ko-KR-Neural2-A) 기준이므로 화자 다양성이 없다.
실제 학습자는 성별·연령·기본 음역이 제각각이라 F0 절대값 기준은 그대로
쓸 수 없고 화자 정규화가 필요하다 — 인계 항목.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Reference:
    name: str
    mean: float
    sd: float
    unit: str

    def z(self, value: float) -> float:
        return (value - self.mean) / self.sd if self.sd else 0.0

    def describe(self, value: float) -> str:
        z = self.z(value)
        if abs(z) < 1.0:
            verdict = "정상 범위"
        elif abs(z) < 2.0:
            verdict = "다소 " + ("높음" if z > 0 else "낮음")
        else:
            verdict = "뚜렷하게 " + ("높음" if z > 0 else "낮음")
        return f"{value:.2f}{self.unit} (참조 {self.mean:.2f}±{self.sd:.2f}, z={z:+.1f}, {verdict})"


# 2026-07-21, train clean 6건 산출. 값이 바뀌면 재산출하고 사이클을 기록한다.
SPEECH_RATE = Reference("발화 속도", 2.65, 0.45, " 음절/초")
ARTICULATION_RATE = Reference("조음 속도", 3.01, 0.49, " 음절/초")
F0_RANGE = Reference("F0 변화폭", 13.70, 1.19, " 반음")
F0_MEAN = Reference("F0 평균", 275.18, 8.56, "Hz")
LONGEST_PAUSE = Reference("최장 휴지", 0.33, 0.02, "초")
PAUSE_COUNT = Reference("휴지 개수", 1.50, 0.50, "회")

REFERENCE_NOTE = (
    "참조 통계는 원어민 수준 발화(train clean 6건, ko-KR-Neural2-A) 기준이다. "
    "z 는 참조 대비 표준편차 배수이며 |z|<1 은 정상 범위다. "
    "단일 합성 음성 기준이라 화자 다양성이 반영되지 않았으므로, F0 절대값보다 "
    "변화폭·속도·휴지의 이탈을 우선 근거로 삼아라."
)


def prosody_block(
    *,
    speech_rate: float,
    articulation_rate: float,
    f0_range_st: float,
    f0_mean_hz: float,
    longest_pause: float,
    pause_count: int,
) -> str:
    return (
        f"[원어민 참조 대비]\n"
        f"  발화 속도 : {SPEECH_RATE.describe(speech_rate)}\n"
        f"  조음 속도 : {ARTICULATION_RATE.describe(articulation_rate)}\n"
        f"  F0 변화폭 : {F0_RANGE.describe(f0_range_st)}\n"
        f"  F0 평균   : {F0_MEAN.describe(f0_mean_hz)}\n"
        f"  최장 휴지 : {LONGEST_PAUSE.describe(longest_pause)}\n"
        f"  휴지 개수 : {PAUSE_COUNT.describe(float(pause_count))}\n"
        f"  ※ {REFERENCE_NOTE}\n"
    )
