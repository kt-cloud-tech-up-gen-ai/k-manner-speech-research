"""음향 특징 추출. 3안 공유 · 결정적 · 파일 단위 메모이제이션.

**하나의 추출기를 세 안이 공유한다.** 안마다 따로 추출하면 같은 오디오에서
다른 특징이 나올 수 있고, 그러면 점수 차이가 아키텍처 차이인지 특징 추출
차이인지 분리되지 않아 C2 비교가 무너진다. 추출기는 전체 특징을 계산하고,
각 안은 **소비 깊이만** 다르게 한다.

- A안: F0 곡선 전체, 음절 리듬, 휴지 분포까지 사용
- B안: 요약 통계량(F0 평균·표준편차, RMS, 발화 속도)만 사용
- C안: 1차에 B안 수준, 승격 시 A안 수준

Phase A의 `common/` 과 같은 급으로 다룬다 — 작성 후 동결하며, 결정성은
상시 테스트로 감시한다.
"""

from __future__ import annotations

import functools
import hashlib
import math
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

# 무음 판정 임계 (dB, 최대 강도 대비). Praat 기본 관행을 따른다.
SILENCE_DB_BELOW_PEAK = 25.0
MIN_PAUSE_SEC = 0.15
F0_FLOOR_HZ = 60.0
F0_CEILING_HZ = 400.0


@dataclass(slots=True)
class AcousticFeatures:
    """추출 결과. 요약 통계량과 곡선을 함께 담는다."""

    duration_sec: float

    # ── 요약 통계량 (B안이 쓰는 범위) ──
    f0_mean_hz: float
    f0_std_hz: float
    f0_range_semitones: float
    intensity_mean_db: float
    intensity_std_db: float
    voiced_ratio: float
    speech_rate_syll_per_sec: float
    articulation_rate_syll_per_sec: float
    pause_count: int
    pause_total_sec: float
    longest_pause_sec: float

    # ── 곡선·분포 (A안이 추가로 쓰는 범위) ──
    f0_contour_hz: list[float] = field(default_factory=list)
    f0_times_sec: list[float] = field(default_factory=list)
    intensity_contour_db: list[float] = field(default_factory=list)
    pause_spans: list[tuple[float, float]] = field(default_factory=list)
    final_f0_slope_semitones_per_sec: float = 0.0

    def summary(self) -> dict[str, Any]:
        """B안용 — 곡선을 뺀 요약만."""
        d = asdict(self)
        for key in (
            "f0_contour_hz", "f0_times_sec", "intensity_contour_db", "pause_spans"
        ):
            d.pop(key, None)
        return d

    def full(self) -> dict[str, Any]:
        """A안용 — 전부."""
        return asdict(self)


def _hz_to_semitones(hz: np.ndarray, ref: float) -> np.ndarray:
    with np.errstate(divide="ignore", invalid="ignore"):
        return 12.0 * np.log2(np.where(hz > 0, hz, np.nan) / ref)


@functools.lru_cache(maxsize=512)
def extract(path_str: str) -> AcousticFeatures:
    """WAV 1개의 음향 특징. 같은 파일이면 같은 결과가 나와야 한다.

    메모이제이션은 성능이 아니라 **일관성**을 위해서다 — 같은 실행 안에서
    같은 파일이 두 번 다른 값을 내면 안 된다.
    """
    import parselmouth  # 무거우므로 지연 임포트

    path = Path(path_str)
    if not path.exists():
        raise FileNotFoundError(f"오디오 없음: {path}")

    sound = parselmouth.Sound(str(path))
    duration = float(sound.get_total_duration())

    pitch = sound.to_pitch(pitch_floor=F0_FLOOR_HZ, pitch_ceiling=F0_CEILING_HZ)
    f0 = np.asarray(pitch.selected_array["frequency"], dtype=float)
    f0_times = np.asarray(pitch.xs(), dtype=float)
    voiced = f0 > 0
    voiced_f0 = f0[voiced]

    if voiced_f0.size:
        f0_mean = float(voiced_f0.mean())
        f0_std = float(voiced_f0.std())
        st = _hz_to_semitones(voiced_f0, f0_mean)
        st = st[~np.isnan(st)]
        # 극단값에 좌우되지 않도록 5~95 백분위 폭을 쓴다.
        f0_range_st = float(np.percentile(st, 95) - np.percentile(st, 5)) if st.size else 0.0
    else:
        f0_mean = f0_std = f0_range_st = 0.0

    intensity = sound.to_intensity(minimum_pitch=F0_FLOOR_HZ)
    intens = np.asarray(intensity.values[0], dtype=float)
    intens = intens[np.isfinite(intens)]
    intens_mean = float(intens.mean()) if intens.size else 0.0
    intens_std = float(intens.std()) if intens.size else 0.0

    pause_spans = _detect_pauses(intensity, duration)
    pause_total = sum(end - start for start, end in pause_spans)
    longest_pause = max((end - start for start, end in pause_spans), default=0.0)

    # 음절 수는 유성 구간 수로 근사한다. 한국어는 음절이 대체로 모음을
    # 포함하므로 유성 구간 개수가 음절 수의 하한 근사가 된다.
    syllables = _count_voiced_runs(voiced)
    speech_rate = syllables / duration if duration > 0 else 0.0
    speaking_time = max(1e-6, duration - pause_total)
    articulation_rate = syllables / speaking_time

    return AcousticFeatures(
        duration_sec=round(duration, 4),
        f0_mean_hz=round(f0_mean, 3),
        f0_std_hz=round(f0_std, 3),
        f0_range_semitones=round(f0_range_st, 3),
        intensity_mean_db=round(intens_mean, 3),
        intensity_std_db=round(intens_std, 3),
        voiced_ratio=round(float(voiced.mean()) if voiced.size else 0.0, 4),
        speech_rate_syll_per_sec=round(speech_rate, 3),
        articulation_rate_syll_per_sec=round(articulation_rate, 3),
        pause_count=len(pause_spans),
        pause_total_sec=round(pause_total, 3),
        longest_pause_sec=round(longest_pause, 3),
        f0_contour_hz=[round(v, 2) for v in f0.tolist()],
        f0_times_sec=[round(v, 4) for v in f0_times.tolist()],
        intensity_contour_db=[round(v, 2) for v in intens.tolist()],
        pause_spans=[(round(a, 3), round(b, 3)) for a, b in pause_spans],
        final_f0_slope_semitones_per_sec=round(
            _final_slope(f0, f0_times, f0_mean), 3
        ),
    )


def _detect_pauses(intensity: Any, duration: float) -> list[tuple[float, float]]:
    """최대 강도 대비 임계 이하가 일정 시간 이상 이어지면 휴지로 본다."""
    values = np.asarray(intensity.values[0], dtype=float)
    times = np.asarray(intensity.xs(), dtype=float)
    finite = np.isfinite(values)
    if not finite.any():
        return []
    threshold = float(values[finite].max()) - SILENCE_DB_BELOW_PEAK
    silent = np.where(finite, values < threshold, True)

    spans: list[tuple[float, float]] = []
    start_idx: int | None = None
    for i, is_silent in enumerate(silent):
        if is_silent and start_idx is None:
            start_idx = i
        elif not is_silent and start_idx is not None:
            span = (float(times[start_idx]), float(times[i]))
            if span[1] - span[0] >= MIN_PAUSE_SEC:
                spans.append(span)
            start_idx = None
    if start_idx is not None:
        span = (float(times[start_idx]), duration)
        if span[1] - span[0] >= MIN_PAUSE_SEC:
            spans.append(span)
    return spans


def _count_voiced_runs(voiced: np.ndarray) -> int:
    if voiced.size == 0:
        return 0
    return int(np.sum(voiced[1:] & ~voiced[:-1]) + (1 if voiced[0] else 0))


def _final_slope(f0: np.ndarray, times: np.ndarray, ref: float) -> float:
    """문말 억양 기울기. 평서/의문 구분과 F0 평탄화 판정의 단서."""
    voiced = f0 > 0
    if voiced.sum() < 4 or ref <= 0:
        return 0.0
    idx = np.where(voiced)[0]
    tail = idx[-max(3, len(idx) // 5):]
    st = _hz_to_semitones(f0[tail], ref)
    t = times[tail]
    ok = ~np.isnan(st)
    if ok.sum() < 2 or (t[ok].max() - t[ok].min()) < 1e-6:
        return 0.0
    slope = np.polyfit(t[ok], st[ok], 1)[0]
    return float(slope) if math.isfinite(slope) else 0.0


def features_fingerprint(f: AcousticFeatures) -> str:
    """결정성 검증용 지문."""
    payload = repr(sorted(asdict(f).items())).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()[:16]
