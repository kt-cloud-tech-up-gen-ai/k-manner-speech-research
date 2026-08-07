"""오디오 payload 검증과 전 구간 window 생성."""

from __future__ import annotations

import io
from dataclasses import dataclass

import numpy as np
import soundfile as sf


class AudioValidationError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True, slots=True)
class DecodedAudio:
    samples: np.ndarray
    sample_rate: int

    @property
    def duration_sec(self) -> float:
        return len(self.samples) / self.sample_rate


@dataclass(frozen=True, slots=True)
class AudioWindow:
    index: int
    start_sec: float
    end_sec: float
    samples: np.ndarray


def decode_audio(
    payload: bytes,
    *,
    max_bytes: int = 50 * 1024 * 1024,
    max_duration_sec: float = 300.0,
) -> DecodedAudio:
    if not payload:
        raise AudioValidationError("zero_length", "빈 오디오 payload입니다")
    if len(payload) > max_bytes:
        raise AudioValidationError("file_too_large", "오디오가 50MB 제한을 초과합니다")
    try:
        samples, sample_rate = sf.read(io.BytesIO(payload), dtype="float32", always_2d=True)
    except (RuntimeError, sf.LibsndfileError) as exc:
        raise AudioValidationError("decode_failure", "지원하지 않거나 손상된 오디오입니다") from exc
    if sample_rate <= 0 or samples.shape[0] == 0:
        raise AudioValidationError("decode_failure", "유효한 오디오 sample이 없습니다")
    mono = np.mean(samples, axis=1, dtype=np.float32)
    if not np.isfinite(mono).all():
        raise AudioValidationError("non_finite_audio", "오디오에 유한하지 않은 sample이 있습니다")
    decoded = DecodedAudio(mono, int(sample_rate))
    if decoded.duration_sec > max_duration_sec + (1.0 / sample_rate):
        raise AudioValidationError("duration_too_long", "오디오가 5분 제한을 초과합니다")
    if float(np.max(np.abs(mono))) < 1e-5:
        raise AudioValidationError("silence", "분석 가능한 음성이 없는 무음 파일입니다")
    return decoded


def make_windows(audio: DecodedAudio, *, max_window_sec: float = 30.0) -> list[AudioWindow]:
    if max_window_sec <= 0:
        raise ValueError("max_window_sec는 양수여야 합니다")
    window_samples = max(1, int(round(audio.sample_rate * max_window_sec)))
    windows: list[AudioWindow] = []
    for index, start in enumerate(range(0, len(audio.samples), window_samples)):
        end = min(len(audio.samples), start + window_samples)
        windows.append(
            AudioWindow(
                index=index,
                start_sec=start / audio.sample_rate,
                end_sec=end / audio.sample_rate,
                samples=audio.samples[start:end],
            )
        )
    if not windows or sum(len(window.samples) for window in windows) != len(audio.samples):
        raise RuntimeError("오디오 window coverage 불변식 위반")
    return windows

