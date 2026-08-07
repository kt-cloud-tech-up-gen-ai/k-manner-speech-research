"""텍스트 입력이 없는 경량 acoustic linear window model."""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from .audio import AudioWindow
from .contract import EMOTIONS

FEATURE_NAMES = (
    "rms",
    "mean_abs",
    "std",
    "peak",
    "zero_crossing_rate",
    "spectral_centroid_norm",
    "spectral_bandwidth_norm",
    "spectral_rolloff85_norm",
)


def extract_acoustic_features(samples: np.ndarray, sample_rate: int) -> np.ndarray:
    if samples.ndim != 1 or len(samples) == 0 or sample_rate <= 0:
        raise ValueError("유효한 mono window가 필요합니다")
    signal = samples.astype(np.float64, copy=False)
    rms = math.sqrt(float(np.mean(np.square(signal))))
    mean_abs = float(np.mean(np.abs(signal)))
    std = float(np.std(signal))
    peak = float(np.max(np.abs(signal)))
    zcr = float(np.mean(np.signbit(signal[1:]) != np.signbit(signal[:-1]))) if len(signal) > 1 else 0.0
    spectrum = np.abs(np.fft.rfft(signal * np.hanning(len(signal))))
    frequencies = np.fft.rfftfreq(len(signal), d=1.0 / sample_rate)
    mass = float(spectrum.sum())
    nyquist = sample_rate / 2.0
    if mass <= 1e-12:
        centroid = bandwidth = rolloff = 0.0
    else:
        centroid_hz = float(np.sum(frequencies * spectrum) / mass)
        bandwidth_hz = math.sqrt(float(np.sum(np.square(frequencies - centroid_hz) * spectrum) / mass))
        cumulative = np.cumsum(spectrum)
        rolloff_hz = float(frequencies[min(int(np.searchsorted(cumulative, 0.85 * mass)), len(frequencies) - 1)])
        centroid = centroid_hz / nyquist
        bandwidth = bandwidth_hz / nyquist
        rolloff = rolloff_hz / nyquist
    return np.asarray((rms, mean_abs, std, peak, zcr, centroid, bandwidth, rolloff), dtype=float)


class LinearWindowModel:
    """JSON weights로만 로드해 pickle 실행 위험을 피한다."""

    def __init__(
        self,
        weights: np.ndarray,
        bias: np.ndarray,
        feature_mean: np.ndarray,
        feature_scale: np.ndarray,
        *,
        version: str,
    ) -> None:
        expected = (len(EMOTIONS), len(FEATURE_NAMES))
        if weights.shape != expected or bias.shape != (len(EMOTIONS),):
            raise ValueError("linear model weight shape 계약 위반")
        if feature_mean.shape != (len(FEATURE_NAMES),) or feature_scale.shape != (len(FEATURE_NAMES),):
            raise ValueError("feature normalization shape 계약 위반")
        if (feature_scale <= 0).any():
            raise ValueError("feature scale은 양수여야 합니다")
        self.weights = weights.astype(float)
        self.bias = bias.astype(float)
        self.feature_mean = feature_mean.astype(float)
        self.feature_scale = feature_scale.astype(float)
        self.version = version

    @classmethod
    def from_json(cls, path: str | Path) -> "LinearWindowModel":
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        if tuple(raw["feature_names"]) != FEATURE_NAMES or tuple(raw["emotions"]) != EMOTIONS:
            raise ValueError("모델의 feature/label 순서가 현재 계약과 다릅니다")
        return cls(
            np.asarray(raw["weights"], dtype=float),
            np.asarray(raw["bias"], dtype=float),
            np.asarray(raw["feature_mean"], dtype=float),
            np.asarray(raw["feature_scale"], dtype=float),
            version=str(raw["version"]),
        )

    def predict(self, window: AudioWindow, sample_rate: int) -> tuple[float, ...]:
        features = extract_acoustic_features(window.samples, sample_rate)
        normalized = (features - self.feature_mean) / self.feature_scale
        logits = self.weights @ normalized + self.bias
        scores = 1.0 / (1.0 + np.exp(-np.clip(logits, -30, 30)))
        return tuple(float(value) for value in scores)

