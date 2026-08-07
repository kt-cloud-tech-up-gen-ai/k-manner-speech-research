import csv
import json

import numpy as np
import soundfile as sf

from k_manner_emotion.prepare import prepare_aihub263


def _write_row(writer, release, item_id, text, emotions, metadata="true"):
    row = {
        "release": release,
        "wav_id": item_id,
        "wav_path": f"{release}/{item_id}.wav",
        "metadata_available": metadata,
        "duration_sec": "1.0",
        "text": text,
        "quality_decision": "keep",
    }
    for index, emotion in enumerate(emotions, start=1):
        row[f"annotator_{index}_emotion"] = emotion
    writer.writerow(row)


def test_prepare_creates_private_rows_and_public_aggregate_only(tmp_path):
    fieldnames = [
        "release", "wav_id", "wav_path", "metadata_available", "duration_sec",
        "text", "quality_decision", *[f"annotator_{i}_emotion" for i in range(1, 6)]
    ]
    manifest = tmp_path / "manifest.tsv"
    audio_root = tmp_path / "audio"
    with manifest.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, delimiter="\t")
        writer.writeheader()
        for release_index, release in enumerate(("release_4", "release_5", "release_5_2")):
            for index in range(4):
                item_id = f"{release}-{index}"
                path = audio_root / release / f"{item_id}.wav"
                path.parent.mkdir(parents=True, exist_ok=True)
                sf.write(
                    path,
                    0.1 * np.sin(np.linspace(0, 20 + release_index * 10 + index, 100)),
                    100,
                )
                _write_row(
                    writer,
                    release,
                    item_id,
                    f"{release} 문장 {index}",
                    ["anger", "anger", "sadness", "neutral", "neutral"],
                )
    private = tmp_path / "private"
    public = tmp_path / "summary.json"
    summary = prepare_aihub263(manifest, audio_root, private, public)
    assert summary["valid_items"] == 12
    assert len((private / "aihub263-gold.jsonl").read_text(encoding="utf-8").splitlines()) == 12
    rendered = public.read_text(encoding="utf-8")
    assert "release_4-0" not in rendered
    assert "normalized_source_text" not in rendered
    assert json.loads(rendered)["folds"][0]["digest"]
