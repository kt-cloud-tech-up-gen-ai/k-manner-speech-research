"""감정 점수화 FastAPI adapter."""

from __future__ import annotations

from dataclasses import asdict
from typing import Annotated
from uuid import uuid4

from fastapi import FastAPI, File, Header, HTTPException, UploadFile, status
from pydantic import BaseModel, ConfigDict, Field

from .audio import AudioValidationError
from .pipeline import InferencePipeline
from .storage import EncryptedAudioStore, OwnerMismatchError


class AnalyzeResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: str
    audio_id: str
    audio_duration_sec: float
    analyzed_duration_sec: float
    window_count: int
    emotion_scores: dict[str, float]
    emotion_decisions: dict[str, bool]
    emotion_intensity: None = None
    timeline: None = None
    timeline_status: str
    timeline_reason: str
    low_confidence: bool
    warnings: list[str] = Field(default_factory=list)
    model_version: str
    calibration_version: str
    thresholds_version: str
    raw_audio_delete_at: str


def create_app(
    pipeline: InferencePipeline,
    store: EncryptedAudioStore,
    *,
    calibration_version: str,
    thresholds_version: str,
) -> FastAPI:
    app = FastAPI(title="K-Manner Speech Emotion API", version="1.0.0")

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "model_version": pipeline.model.version}

    @app.post("/v1/emotion:analyze", response_model=AnalyzeResponse)
    async def analyze(
        audio: Annotated[UploadFile, File(description="최대 5분·50MB 음성")],
        owner_id: Annotated[str, Header(alias="X-Owner-ID", min_length=1)],
    ) -> AnalyzeResponse:
        payload = await audio.read(pipeline.max_bytes + 1)
        try:
            result = pipeline.analyze(payload)
        except AudioValidationError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": exc.code, "message": str(exc)},
            ) from exc
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={"code": "inference_contract_error", "message": str(exc)},
            ) from exc
        stored = store.put(owner_id, payload)
        return AnalyzeResponse(
            request_id=uuid4().hex,
            audio_id=stored.audio_id,
            audio_duration_sec=result.duration_sec,
            analyzed_duration_sec=result.analyzed_duration_sec,
            window_count=result.window_count,
            emotion_scores=result.emotion_scores,
            emotion_decisions=result.emotion_decisions,
            timeline_status=result.timeline_status,
            timeline_reason=result.timeline_reason,
            low_confidence=not any(result.emotion_decisions.values()),
            model_version=result.model_version,
            calibration_version=calibration_version,
            thresholds_version=thresholds_version,
            raw_audio_delete_at=stored.delete_at,
        )

    @app.delete("/v1/audio/{audio_id}", status_code=status.HTTP_204_NO_CONTENT)
    def delete_audio(
        audio_id: str,
        owner_id: Annotated[str, Header(alias="X-Owner-ID", min_length=1)],
    ) -> None:
        try:
            store.delete(owner_id, audio_id)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND) from exc
        except OwnerMismatchError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN) from exc

    return app

