import numpy as np

from k_manner_emotion.frozen_encoder import resample_mono_16k


def test_resample_mono_48k_to_16k_preserves_duration() -> None:
    source = np.linspace(-1.0, 1.0, 48_000, dtype=np.float32)
    result = resample_mono_16k(source, 48_000)
    assert result.dtype == np.float32
    assert len(result) == 16_000


def test_resample_rejects_multichannel() -> None:
    source = np.zeros((100, 2), dtype=np.float32)
    try:
        resample_mono_16k(source, 48_000)
    except ValueError as exc:
        assert "mono" in str(exc)
    else:
        raise AssertionError("multichannel input must fail")
