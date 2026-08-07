"""AI-Hub 263 private gold/split과 Git-safe 집계를 생성한다."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from typing import Any

from .contract import AIHUB_PANEL, EMOTIONS, SourceKind, UsageTier
from .labels import build_gold, gwet_ac1, raw_binary_agreement
from .splits import ManifestRecord, build_release_folds, public_fold_summary
from .tracking import atomic_write_json


def sha256_file(path: Path, *, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def _private_payload(
    row: dict[str, str], audio_root: Path
) -> tuple[dict[str, Any], ManifestRecord, list[frozenset[str]]]:
    selections = [frozenset((row[f"annotator_{index}_emotion"],)) for index in range(1, 6)]
    gold = build_gold(selections, AIHUB_PANEL)
    wav_path = audio_root / row["wav_path"]
    if not wav_path.is_file():
        raise FileNotFoundError(wav_path)
    audio_sha256 = sha256_file(wav_path)
    item_id = row["wav_id"]
    quality = row.get("quality_decision") or "unknown"
    private = {
        "item_id": item_id,
        "release": row["release"],
        "wav_path": row["wav_path"],
        "audio_sha256": audio_sha256,
        "duration_sec": float(row["duration_sec"]),
        "normalized_source_text": row["text"],
        "quality_decision": quality,
        "usage_tier": UsageTier.RESEARCH_RESTRICTED.value,
        "source_kind": SourceKind.NATURAL.value,
        "contract_version": "1.0.0",
        "panel_name": gold.panel_name,
        "human_mean": dict(zip(EMOTIONS, gold.human_mean, strict=True)),
        "vote_counts": dict(zip(EMOTIONS, gold.vote_counts, strict=True)),
        "hard_gold": dict(zip(EMOTIONS, gold.hard_gold, strict=True)),
        "hard_mask": dict(zip(EMOTIONS, gold.hard_mask, strict=True)),
        "valid_raters": gold.valid_raters,
        "intensity_status": "deferred: official intensity semantics unverified",
    }
    split_record = ManifestRecord(
        item_id=item_id,
        release=row["release"],
        transcript=row["text"],
        audio_sha256=audio_sha256,
        usage_tier=UsageTier.RESEARCH_RESTRICTED,
    )
    return private, split_record, selections


def prepare_aihub263(
    manifest_path: str | Path,
    audio_root: str | Path,
    private_dir: str | Path,
    public_summary_path: str | Path,
) -> dict[str, Any]:
    manifest = Path(manifest_path)
    root = Path(audio_root)
    destination = Path(private_dir)
    destination.mkdir(parents=True, exist_ok=True)
    private_rows: list[dict[str, Any]] = []
    split_records: list[ManifestRecord] = []
    agreement_records: list[list[frozenset[str]]] = []
    quarantine: Counter[str] = Counter()
    release_counts: Counter[str] = Counter()
    quality_counts: Counter[str] = Counter()
    positive_mass = Counter({emotion: 0.0 for emotion in EMOTIONS})
    with manifest.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            if row.get("metadata_available") != "true":
                quarantine["metadata_unavailable"] += 1
                continue
            try:
                private, split_record, selections = _private_payload(row, root)
            except (KeyError, TypeError, ValueError):
                quarantine["invalid_panel_or_field"] += 1
                continue
            private_rows.append(private)
            split_records.append(split_record)
            agreement_records.append(selections)
            release_counts[row["release"]] += 1
            quality_counts[private["quality_decision"]] += 1
            positive_mass.update(private["human_mean"])
    folds = build_release_folds(split_records)
    private_rows.sort(key=lambda item: item["item_id"])
    private_jsonl = destination / "aihub263-gold.jsonl"
    private_jsonl.write_text(
        "".join(json.dumps(item, ensure_ascii=False, sort_keys=True) + "\n" for item in private_rows),
        encoding="utf-8",
    )
    atomic_write_json(
        destination / "aihub263-folds.json",
        {"folds": [asdict(fold) for fold in folds]},
    )
    summary = {
        "dataset_id": "AIHub_Conversation_Emotion_Classification",
        "contract_version": "1.0.0",
        "source_manifest_sha256": sha256_file(manifest),
        "private_gold_sha256": sha256_file(private_jsonl),
        "valid_items": len(private_rows),
        "quarantine": dict(sorted(quarantine.items())),
        "release_counts": dict(sorted(release_counts.items())),
        "quality_counts": dict(sorted(quality_counts.items())),
        "soft_positive_mass": {emotion: positive_mass[emotion] for emotion in EMOTIONS},
        "raw_binary_agreement": raw_binary_agreement(agreement_records, AIHUB_PANEL),
        "gwet_ac1": gwet_ac1(agreement_records, AIHUB_PANEL),
        "folds": [public_fold_summary(fold) for fold in folds],
        "row_level_public": False,
        "intensity_status": "deferred: official intensity semantics unverified",
        "timeline_status": "deferred",
        "timeline_reason": "temporal emotion labels unavailable or ineligible",
    }
    atomic_write_json(public_summary_path, summary)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--audio-root", type=Path, required=True)
    parser.add_argument("--private-dir", type=Path, required=True)
    parser.add_argument("--public-summary", type=Path, required=True)
    args = parser.parse_args()
    summary = prepare_aihub263(
        args.manifest, args.audio_root, args.private_dir, args.public_summary
    )
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
