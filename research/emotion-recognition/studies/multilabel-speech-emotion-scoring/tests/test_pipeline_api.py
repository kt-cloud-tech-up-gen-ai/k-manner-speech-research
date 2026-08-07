import io
import json
from datetime import UTC, datetime, timedelta

import numpy as np
import pytest
import soundfile as sf
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from k_manner_emotion.api import create_app
from k_manner_emotion.audio import AudioValidationError, AudioWindow, decode_audio
from k_manner_emotion.model import FEATURE_NAMES, LinearWindowModel, extract_acoustic_features
from k_manner_emotion.pipeline import InferencePipeline
from k_manner_emotion.storage import EncryptedAudioStore, OwnerMismatchError


class IndexModel:
    version = "fixture-v1"

    def predict(self, window: AudioWindow, sample_rate: int):
        scores = [0.1] * 7
        scores[window.index % 7] = 0.9
        return scores


def _wav_bytes(duration_sec=1.0, sample_rate=100):
    time = np.arange(int(duration_sec * sample_rate)) / sample_rate
    samples = (0.1 * np.sin(2 * np.pi * 2 * time)).astype("float32")
    buffer = io.BytesIO()
    sf.write(buffer, samples, sample_rate, format="WAV", subtype="PCM_16")
    return buffer.getvalue()


def test_sixty_seconds_uses_both_windows_and_full_duration():
    pipeline = InferencePipeline(IndexModel(), thresholds=[0.5] * 7)
    result = pipeline.analyze(_wav_bytes(60.0))
    assert result.duration_sec == pytest.approx(60.0)
    assert result.analyzed_duration_sec == pytest.approx(60.0)
    assert result.window_count == 2
    assert result.emotion_scores["anger"] == pytest.approx(0.5)
    assert result.emotion_scores["sadness"] == pytest.approx(0.5)
    assert result.window_provenance[0]["start_sec"] == 0
    assert result.window_provenance[-1]["end_sec"] == pytest.approx(60)


def test_decode_rejects_empty_silent_and_duration_limit():
    with pytest.raises(AudioValidationError, match="빈 오디오"):
        decode_audio(b"")
    silent = io.BytesIO()
    sf.write(silent, np.zeros(100, dtype="float32"), 100, format="WAV")
    with pytest.raises(AudioValidationError, match="무음"):
        decode_audio(silent.getvalue())
    with pytest.raises(AudioValidationError, match="5분"):
        decode_audio(_wav_bytes(2), max_duration_sec=1)


def test_acoustic_feature_contract_and_json_linear_model(tmp_path):
    payload = _wav_bytes(1)
    decoded = decode_audio(payload)
    features = extract_acoustic_features(decoded.samples, decoded.sample_rate)
    assert features.shape == (len(FEATURE_NAMES),)
    model_path = tmp_path / "model.json"
    model_path.write_text(
        json.dumps(
            {
                "version": "linear-fixture",
                "feature_names": FEATURE_NAMES,
                "emotions": ["anger", "sadness", "neutral", "happiness", "fear", "disgust", "surprise"],
                "weights": np.zeros((7, len(FEATURE_NAMES))).tolist(),
                "bias": np.zeros(7).tolist(),
                "feature_mean": np.zeros(len(FEATURE_NAMES)).tolist(),
                "feature_scale": np.ones(len(FEATURE_NAMES)).tolist(),
            }
        ),
        encoding="utf-8",
    )
    model = LinearWindowModel.from_json(model_path)
    window = AudioWindow(0, 0, 1, decoded.samples)
    assert model.predict(window, decoded.sample_rate) == pytest.approx((0.5,) * 7)


def test_encrypted_store_owner_scope_ttl_and_delete(tmp_path):
    store = EncryptedAudioStore(tmp_path, Fernet.generate_key())
    now = datetime(2026, 8, 4, tzinfo=UTC)
    record = store.put("owner-a", b"raw-audio", now=now)
    assert b"raw-audio" not in (tmp_path / f"{record.audio_id}.bin").read_bytes()
    assert store.get("owner-a", record.audio_id, now=now) == b"raw-audio"
    with pytest.raises(OwnerMismatchError):
        store.get("owner-b", record.audio_id, now=now)
    assert store.purge_expired(now=now + timedelta(days=31)) == 1
    with pytest.raises(FileNotFoundError):
        store.get("owner-a", record.audio_id, now=now + timedelta(days=31))


def test_retention_sweep_removes_orphan_ciphertext_and_survives_bad_metadata(tmp_path):
    store = EncryptedAudioStore(tmp_path, Fernet.generate_key())
    orphan_id = "a" * 32
    (tmp_path / f"{orphan_id}.bin").write_bytes(b"orphan")
    bad_id = "b" * 32
    (tmp_path / f"{bad_id}.bin").write_bytes(b"cipher")
    (tmp_path / f"{bad_id}.json").write_text("not-json", encoding="utf-8")
    assert store.purge_expired() == 2
    assert list(tmp_path.iterdir()) == []


def test_api_analyze_delete_and_negative_inputs(tmp_path):
    store = EncryptedAudioStore(tmp_path, Fernet.generate_key())
    pipeline = InferencePipeline(IndexModel(), thresholds=[0.5] * 7)
    client = TestClient(
        create_app(
            pipeline,
            store,
            calibration_version="identity-v1",
            thresholds_version="fixture-v1",
        )
    )
    response = client.post(
        "/v1/emotion:analyze",
        headers={"X-Owner-ID": "owner-a"},
        files={"audio": ("sample.wav", _wav_bytes(1), "audio/wav")},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["analyzed_duration_sec"] == pytest.approx(1.0)
    assert body["timeline"] is None
    assert body["timeline_status"] == "deferred"
    audio_id = body["audio_id"]
    forbidden = client.delete(f"/v1/audio/{audio_id}", headers={"X-Owner-ID": "owner-b"})
    assert forbidden.status_code == 403
    deleted = client.delete(f"/v1/audio/{audio_id}", headers={"X-Owner-ID": "owner-a"})
    assert deleted.status_code == 204
    missing = client.delete(f"/v1/audio/{audio_id}", headers={"X-Owner-ID": "owner-a"})
    assert missing.status_code == 404
    empty = client.post(
        "/v1/emotion:analyze",
        headers={"X-Owner-ID": "owner-a"},
        files={"audio": ("empty.wav", b"", "audio/wav")},
    )
    assert empty.status_code == 400
    assert empty.json()["detail"]["code"] == "zero_length"
