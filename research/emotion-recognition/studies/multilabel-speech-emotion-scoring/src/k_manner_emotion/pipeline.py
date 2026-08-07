"""전체 파일 decode→window→점수→aggregation→threshold 파이프라인."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, Sequence

from .aggregation import Aggregation, aggregate_scores
from .audio import AudioWindow, decode_audio, make_windows
from .contract import EMOTIONS


class WindowModel(Protocol):
    version: str

    def predict(self, window: AudioWindow, sample_rate: int) -> Sequence[float]: ...


@dataclass(frozen=True, slots=True)
class InferenceResult:
    duration_sec: float
    analyzed_duration_sec: float
    window_count: int
    emotion_scores: dict[str, float]
    emotion_decisions: dict[str, bool]
    window_provenance: tuple[dict[str, float | int], ...]
    model_version: str
    timeline_status: str = "deferred"
    timeline_reason: str = "temporal emotion labels unavailable or ineligible"


class InferencePipeline:
    def __init__(
        self,
        model: WindowModel,
        *,
        thresholds: Sequence[float],
        aggregation: Aggregation = "duration_weighted_mean",
        max_window_sec: float = 30.0,
        max_duration_sec: float = 300.0,
        max_bytes: int = 50 * 1024 * 1024,
    ) -> None:
        if len(thresholds) != len(EMOTIONS) or any(not 0 <= value <= 1 for value in thresholds):
            raise ValueError("threshold 계약 위반")
        self.model = model
        self.thresholds = tuple(float(value) for value in thresholds)
        self.aggregation = aggregation
        self.max_window_sec = max_window_sec
        self.max_duration_sec = max_duration_sec
        self.max_bytes = max_bytes

    def analyze(self, payload: bytes) -> InferenceResult:
        audio = decode_audio(
            payload, max_bytes=self.max_bytes, max_duration_sec=self.max_duration_sec
        )
        windows = make_windows(audio, max_window_sec=self.max_window_sec)
        window_scores = [
            tuple(float(value) for value in self.model.predict(window, audio.sample_rate))
            for window in windows
        ]
        if any(len(scores) != len(EMOTIONS) for scores in window_scores):
            raise ValueError("model output 차원이 계약과 다릅니다")
        durations = [window.end_sec - window.start_sec for window in windows]
        analyzed_duration = sum(durations)
        if abs(analyzed_duration - audio.duration_sec) > 1.0 / audio.sample_rate:
            raise RuntimeError("전체 오디오 coverage 계약 위반")
        aggregate = aggregate_scores(window_scores, durations, method=self.aggregation)
        return InferenceResult(
            duration_sec=audio.duration_sec,
            analyzed_duration_sec=analyzed_duration,
            window_count=len(windows),
            emotion_scores={emotion: aggregate[index] for index, emotion in enumerate(EMOTIONS)},
            emotion_decisions={
                emotion: aggregate[index] >= self.thresholds[index]
                for index, emotion in enumerate(EMOTIONS)
            },
            window_provenance=tuple(
                {"index": window.index, "start_sec": window.start_sec, "end_sec": window.end_sec}
                for window in windows
            ),
            model_version=self.model.version,
        )
