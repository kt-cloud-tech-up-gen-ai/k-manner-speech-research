"""실제 ASGI·암호화 저장 경로의 concurrency 5 fixture 부하검사."""

from __future__ import annotations

import argparse
import io
import json
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import mean
from time import monotonic

import numpy as np
import soundfile as sf
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from .api import create_app
from .audio import AudioWindow
from .pipeline import InferencePipeline
from .storage import EncryptedAudioStore
from .tracking import atomic_write_json


class FixtureModel:
    version = "fixture-infrastructure-only-v1"

    def predict(self, window: AudioWindow, sample_rate: int) -> tuple[float, ...]:
        return (0.2, 0.2, 0.6, 0.2, 0.1, 0.1, 0.1)


def fixture_wav(duration_sec: int, *, sample_rate: int = 8000) -> bytes:
    samples = 0.05 * np.sin(
        2 * np.pi * 220 * np.arange(duration_sec * sample_rate, dtype=np.float32) / sample_rate
    )
    buffer = io.BytesIO()
    sf.write(buffer, samples, sample_rate, format="WAV", subtype="PCM_16")
    return buffer.getvalue()


def _percentile(values: list[float], percentile: float) -> float:
    return float(np.percentile(np.asarray(values), percentile))


def run_load_test(
    *,
    repeats: int = 3,
    one_minute_requests: int = 100,
    five_minute_requests: int = 20,
    concurrency: int = 5,
) -> dict[str, object]:
    payloads = {60: fixture_wav(60), 300: fixture_wav(300)}
    profiles = []
    with tempfile.TemporaryDirectory(prefix="k-manner-load-") as temporary:
        store = EncryptedAudioStore(temporary, Fernet.generate_key())
        app = create_app(
            InferencePipeline(FixtureModel(), thresholds=[0.5] * 7),
            store,
            calibration_version="identity-fixture",
            thresholds_version="fixture-v1",
        )
        client = TestClient(app)
        for repeat in range(1, repeats + 1):
            for duration, count, target in (
                (60, one_minute_requests, 5.0),
                (300, five_minute_requests, 25.0),
            ):
                def request(index: int) -> tuple[float, bool]:
                    started = monotonic()
                    response = client.post(
                        "/v1/emotion:analyze",
                        headers={"X-Owner-ID": f"owner-{index % concurrency}"},
                        files={"audio": ("fixture.wav", payloads[duration], "audio/wav")},
                    )
                    latency = monotonic() - started
                    ok = response.status_code == 200
                    if ok:
                        body = response.json()
                        ok = (
                            body["analyzed_duration_sec"] == duration
                            and len(body["emotion_scores"]) == 7
                        )
                        client.delete(
                            f"/v1/audio/{body['audio_id']}",
                            headers={"X-Owner-ID": f"owner-{index % concurrency}"},
                        )
                    return latency, ok

                with ThreadPoolExecutor(max_workers=concurrency) as pool:
                    results = list(pool.map(request, range(count)))
                latencies = [latency for latency, _ in results]
                successes = sum(ok for _, ok in results)
                p95 = _percentile(latencies, 95)
                profiles.append(
                    {
                        "repeat": repeat,
                        "duration_sec": duration,
                        "requests": count,
                        "concurrency": concurrency,
                        "successes": successes,
                        "error_rate": 1.0 - successes / count,
                        "mean_sec": mean(latencies),
                        "p95_sec": p95,
                        "target_p95_sec": target,
                        "pass": successes / count >= 0.95 and p95 <= target,
                    }
                )
    return {
        "scope": "infrastructure-only fixture model; not a production-model latency claim",
        "profiles": profiles,
        "all_pass": all(profile["pass"] for profile in profiles),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = run_load_test()
    atomic_write_json(args.out, result)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()

