#!/usr/bin/env python3
"""AI-Hub 263 세 릴리스의 CP949 메타데이터를 UTF-8 manifest로 통합한다."""

import csv
import json
import wave
from collections import Counter
from pathlib import Path


ROOT = Path("datasets/raw/aihub_263_conversation_emotion")
METADATA_ROOT = Path("datasets/manifests/aihub_263_conversation_emotion")
OUTPUT = Path("datasets/manifests/aihub_263_conversation_emotion.tsv")
SUMMARY = Path("datasets/manifests/aihub_263_conversation_emotion.summary.json")
RELEASES = {
    "release_4": METADATA_ROOT / "release_4.original-cp949.csv",
    "release_5": METADATA_ROOT / "release_5.original-cp949.csv",
    "release_5_2": METADATA_ROOT / "release_5_2.original-cp949.csv",
}
ANNOTATORS = range(1, 6)


def normalize_emotion(value):
    return value.strip().lower()


def audio_info(path):
    with wave.open(str(path), "rb") as wav:
        frames = wav.getnframes()
        sample_rate = wav.getframerate()
        return {
            "duration_sec": f"{frames / sample_rate:.6f}",
            "sample_rate": sample_rate,
            "channels": wav.getnchannels(),
            "sample_width_bytes": wav.getsampwidth(),
        }


fieldnames = [
    "release",
    "wav_id",
    "wav_path",
    "metadata_available",
    "duration_sec",
    "sample_rate",
    "channels",
    "sample_width_bytes",
    "text",
    "situation_emotion",
    "majority_emotion",
    "majority_votes",
    "majority_tied",
    "age",
    "gender",
]
for number in ANNOTATORS:
    fieldnames.extend([f"annotator_{number}_emotion", f"annotator_{number}_intensity"])

rows = []
release_counts = {}
metadata_counts = {}
emotion_counts = Counter()
tie_count = 0
metadata_without_audio = {}
audio_without_metadata = {}

for release, metadata_path in RELEASES.items():
    wav_directory = ROOT / release
    wav_by_id = {path.stem: path for path in wav_directory.glob("*.wav")}
    if len(wav_by_id) != len(list(wav_directory.glob("*.wav"))):
        raise ValueError(f"{release}: duplicate WAV stem")

    with metadata_path.open(encoding="cp949", newline="") as handle:
        metadata_rows = list(csv.DictReader(handle))
    metadata_by_id = {row["wav_id"]: row for row in metadata_rows}
    if len(metadata_by_id) != len(metadata_rows):
        raise ValueError(f"{release}: duplicate metadata wav_id")

    missing_audio = sorted(set(metadata_by_id) - set(wav_by_id))
    extra_audio = sorted(set(wav_by_id) - set(metadata_by_id))
    metadata_without_audio[release] = missing_audio
    audio_without_metadata[release] = extra_audio

    for wav_id in sorted(wav_by_id):
        source = metadata_by_id.get(wav_id)
        wav_path = wav_by_id[wav_id]
        row = {
            "release": release,
            "wav_id": wav_id,
            "wav_path": str(wav_path.relative_to(ROOT)),
            "metadata_available": str(source is not None).lower(),
            **audio_info(wav_path),
            "text": "",
            "situation_emotion": "",
            "majority_emotion": "",
            "majority_votes": "",
            "majority_tied": "",
            "age": "",
            "gender": "",
        }
        for number in ANNOTATORS:
            row[f"annotator_{number}_emotion"] = ""
            row[f"annotator_{number}_intensity"] = ""

        if source is None:
            rows.append(row)
            continue

        annotations = [
            normalize_emotion(source[f"{number}번 감정"]) for number in ANNOTATORS
        ]
        votes = Counter(annotations)
        majority_votes = max(votes.values())
        winners = sorted(
            emotion for emotion, count in votes.items() if count == majority_votes
        )
        tied = len(winners) > 1
        tie_count += int(tied)
        majority = "|".join(winners)
        emotion_counts[majority] += 1

        row.update({
            "text": source["발화문"].strip(),
            "situation_emotion": normalize_emotion(source["상황"]),
            "majority_emotion": majority,
            "majority_votes": majority_votes,
            "majority_tied": str(tied).lower(),
            "age": source["나이"].strip(),
            "gender": source["성별"].strip().lower(),
        })
        for number, emotion in zip(ANNOTATORS, annotations):
            intensity_key = f"{number}번 감정세기"
            if number == 4:
                intensity_key = "4번감정세기"
            row[f"annotator_{number}_emotion"] = emotion
            row[f"annotator_{number}_intensity"] = source[intensity_key].strip()
        rows.append(row)

    release_counts[release] = len(wav_by_id)
    metadata_counts[release] = len(metadata_rows)

OUTPUT.parent.mkdir(parents=True, exist_ok=True)
with OUTPUT.open("w", encoding="utf-8", newline="") as handle:
    writer = csv.DictWriter(handle, fieldnames=fieldnames, delimiter="\t")
    writer.writeheader()
    writer.writerows(rows)

summary = {
    "rows": len(rows),
    "release_counts": release_counts,
    "metadata_counts": metadata_counts,
    "majority_emotion_counts": dict(sorted(emotion_counts.items())),
    "majority_tie_count": tie_count,
    "metadata_without_audio": metadata_without_audio,
    "audio_without_metadata": audio_without_metadata,
}
SUMMARY.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
print(json.dumps(summary, ensure_ascii=False))
