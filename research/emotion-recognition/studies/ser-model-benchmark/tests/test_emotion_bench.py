import json
import subprocess
import sys

from poc.emotion_bench.metrics import (
    classification_report,
    latency_report,
    majority_vote,
)
from poc.emotion_bench.hf_audio import load_mono_16k
from poc.emotion_bench.hf_emotion_zero_shot import select_balanced_unique


def test_invalid_prediction_is_scored_as_wrong():
    report = classification_report(
        ["angry", "happy", "neutral", "sad"],
        ["angry", None, "bogus", "sad"],
        ["angry", "happy", "neutral", "sad"],
    )
    assert report["invalid_count"] == 2
    assert report["accuracy"] == 0.5
    assert report["macro_f1"] < 1


def test_latency_report_includes_required_mean_and_tail():
    report = latency_report([1.0, 2.0, 3.0, 4.0])
    assert report["mean_sec"] == 2.5
    assert report["p50_sec"] == 2.5
    assert report["p95_sec"] > report["p50_sec"]


def test_majority_vote_with_tie_abstains():
    assert majority_vote(
        [["angry", "happy"], ["happy", "happy"]],
        ["angry", "happy"],
    ) == [None, "happy"]


def test_hf_audio_loader_resamples_stereo_to_mono_16k(tmp_path):
    import numpy as np
    import soundfile as sf

    source = np.column_stack(
        (np.linspace(-0.2, 0.2, 4800), np.linspace(0.2, -0.2, 4800))
    ).astype("float32")
    path = tmp_path / "stereo.wav"
    sf.write(path, source, 48000)
    loaded = load_mono_16k(str(path))
    assert loaded.ndim == 1
    assert len(loaded) == 1600


def test_aihub_tsv_selection_uses_tab_delimiter(tmp_path):
    path = tmp_path / "manifest.tsv"
    labels = ("anger", "fear", "happiness", "sadness", "surprise")
    path.write_text(
        "id\temotion\tduration_sec\twav_path\ttext_path\ttext\n"
        + "".join(
            f"id-{label}\t{label}\t1.0\t{label}.wav\t{label}.txt\t문장 {label}\n"
            for label in labels
        ),
        encoding="utf-8",
    )
    rows = select_balanced_unique(path, per_class=1, seed=42)
    assert {row["emotion"] for row in rows} == set(labels)


def test_combine_folds_can_reuse_gold_from_final_result(tmp_path):
    labels = ("angry", "happy", "neutral", "sad")
    reference_rows = []
    pred_root = tmp_path / "pred"
    for speaker in ("F1", "M1"):
        predictions = []
        for index, label in enumerate(labels):
            item_id = f"{speaker}-{index}"
            reference_rows.append(
                {"id": item_id, "speaker": speaker, "gold": label, "pred": label}
            )
            predictions.append({"id": item_id, "label": label})
        speaker_dir = pred_root / speaker
        speaker_dir.mkdir(parents=True)
        (speaker_dir / "candidate.json").write_text(
            json.dumps(
                {
                    "candidate": {
                        "provider": "test",
                        "model": "test-model",
                        "effort": "low",
                    },
                    "item_set_sha256": speaker,
                    "batches": [
                        {
                            "n_items": 4,
                            "latency_sec": 1.0,
                            "latency_sec_per_item_effective": 0.25,
                            "predictions": predictions,
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
    reference_path = tmp_path / "reference.json"
    reference_path.write_text(
        json.dumps({"predictions": reference_rows}),
        encoding="utf-8",
    )
    out_path = tmp_path / "combined.json"
    subprocess.run(
        [
            sys.executable,
            "-m",
            "poc.emotion_bench.combine_folds",
            "--pred-dir",
            str(pred_root),
            "--gold-reference",
            str(reference_path),
            "--candidate-slug",
            "candidate",
            "--out",
            str(out_path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    result = json.loads(out_path.read_text(encoding="utf-8"))
    assert result["n_folds"] == 2
    assert result["metrics"]["macro_f1"] == 1.0
