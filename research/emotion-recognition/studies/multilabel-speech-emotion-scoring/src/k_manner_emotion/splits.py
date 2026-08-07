"""release holdout과 누수 방지 split."""

from __future__ import annotations

import hashlib
import json
import random
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from typing import Iterable, Sequence

from .contract import SourceKind, UsageTier

RELEASES = ("release_4", "release_5", "release_5_2")


@dataclass(frozen=True, slots=True)
class ManifestRecord:
    item_id: str
    release: str
    transcript: str
    audio_sha256: str
    usage_tier: UsageTier
    source_kind: SourceKind = SourceKind.NATURAL


@dataclass(frozen=True, slots=True)
class Fold:
    held_out_release: str
    train_ids: tuple[str, ...]
    validation_ids: tuple[str, ...]
    test_ids: tuple[str, ...]
    excluded_same_transcript_ids: tuple[str, ...]
    digest: str


def normalize_transcript(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", text).strip().lower()
    normalized = re.sub(r"\s+", " ", normalized)
    normalized = re.sub(r"^[.!?…。！？「」\"'‘’“”]+", "", normalized)
    normalized = re.sub(r"[.!?…。！？「」\"'‘’“”]+$", "", normalized).strip()
    return normalized


def _digest_fold(payload: dict[str, object]) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _partition_groups(
    records: Sequence[ManifestRecord], seed: int, validation_fraction: float
) -> tuple[list[ManifestRecord], list[ManifestRecord]]:
    groups: dict[str, list[ManifestRecord]] = defaultdict(list)
    for record in records:
        groups[normalize_transcript(record.transcript)].append(record)
    names = sorted(groups)
    random.Random(seed).shuffle(names)
    n_validation = int(round(len(names) * validation_fraction))
    if len(names) > 1:
        n_validation = max(1, min(len(names) - 1, n_validation))
    validation_names = set(names[:n_validation])
    train = [record for name in names if name not in validation_names for record in groups[name]]
    validation = [record for name in names if name in validation_names for record in groups[name]]
    return sorted(train, key=lambda item: item.item_id), sorted(validation, key=lambda item: item.item_id)


def build_release_folds(
    records: Iterable[ManifestRecord],
    *,
    releases: Sequence[str] = RELEASES,
    seed: int = 42,
    validation_fraction: float = 0.20,
) -> list[Fold]:
    items = sorted(records, key=lambda item: item.item_id)
    if not 0 < validation_fraction < 1:
        raise ValueError("validation_fraction은 (0, 1) 범위여야 합니다")
    natural = [item for item in items if item.source_kind == SourceKind.NATURAL]
    synthetic = [item for item in items if item.source_kind == SourceKind.SYNTHETIC]
    unknown_releases = {item.release for item in natural} - set(releases)
    if unknown_releases:
        raise ValueError(f"알 수 없는 natural release: {sorted(unknown_releases)}")
    folds: list[Fold] = []
    for held_out in releases:
        test = [item for item in natural if item.release == held_out]
        if not test:
            raise ValueError(f"test release가 비어 있습니다: {held_out}")
        test_transcripts = {normalize_transcript(item.transcript) for item in test}
        candidates = [item for item in natural if item.release != held_out]
        excluded = [item for item in candidates if normalize_transcript(item.transcript) in test_transcripts]
        candidates = [item for item in candidates if normalize_transcript(item.transcript) not in test_transcripts]
        eligible_synthetic = [
            item for item in synthetic if normalize_transcript(item.transcript) not in test_transcripts
        ]
        excluded.extend(
            item for item in synthetic if normalize_transcript(item.transcript) in test_transcripts
        )
        train, validation = _partition_groups(candidates, seed, validation_fraction)
        train = sorted([*train, *eligible_synthetic], key=lambda item: item.item_id)
        payload = {
            "held_out_release": held_out,
            "train_ids": [item.item_id for item in train],
            "validation_ids": [item.item_id for item in validation],
            "test_ids": [item.item_id for item in test],
            "excluded_same_transcript_ids": [item.item_id for item in excluded],
            "seed": seed,
        }
        fold = Fold(
            held_out,
            tuple(payload["train_ids"]),
            tuple(payload["validation_ids"]),
            tuple(payload["test_ids"]),
            tuple(payload["excluded_same_transcript_ids"]),
            _digest_fold(payload),
        )
        validate_fold(items, fold)
        folds.append(fold)
    test_ids = [item_id for fold in folds for item_id in fold.test_ids]
    natural_ids = [item.item_id for item in natural]
    if sorted(test_ids) != sorted(natural_ids):
        raise ValueError("각 natural 항목은 전체 fold에서 정확히 한 번 test여야 합니다")
    return folds


def validate_fold(records: Sequence[ManifestRecord], fold: Fold) -> None:
    by_id = {record.item_id: record for record in records}
    if len(by_id) != len(records):
        raise ValueError("item_id 중복")
    checksum_releases: dict[str, set[str]] = defaultdict(set)
    for record in records:
        if record.source_kind == SourceKind.NATURAL:
            checksum_releases[record.audio_sha256].add(record.release)
    if any(len(releases) > 1 for releases in checksum_releases.values()):
        raise ValueError("release 경계를 넘는 audio checksum 중복")
    roles = [set(fold.train_ids), set(fold.validation_ids), set(fold.test_ids)]
    if roles[0] & roles[1] or roles[0] & roles[2] or roles[1] & roles[2]:
        raise ValueError("split ID overlap")
    try:
        train, validation, test = ([by_id[item_id] for item_id in ids] for ids in roles)
    except KeyError as exc:
        raise ValueError(f"split이 알 수 없는 ID를 참조합니다: {exc.args[0]}") from exc
    if any(item.source_kind == SourceKind.SYNTHETIC for item in [*validation, *test]):
        raise ValueError("synthetic은 train-only입니다")
    train_norm = {normalize_transcript(item.transcript) for item in train}
    validation_norm = {normalize_transcript(item.transcript) for item in validation}
    test_norm = {normalize_transcript(item.transcript) for item in test}
    if train_norm & validation_norm or train_norm & test_norm or validation_norm & test_norm:
        raise ValueError("normalized transcript overlap")
    role_for_checksum: dict[str, str] = {}
    tier_for_checksum: dict[str, UsageTier] = {}
    for role, role_items in zip(("train", "validation", "test"), (train, validation, test), strict=True):
        for item in role_items:
            prior_role = role_for_checksum.setdefault(item.audio_sha256, role)
            if prior_role != role:
                raise ValueError("audio checksum overlap")
            prior_tier = tier_for_checksum.setdefault(item.audio_sha256, item.usage_tier)
            if prior_tier != item.usage_tier:
                raise ValueError("같은 오디오 checksum에 서로 다른 usage tier")


def public_fold_summary(fold: Fold) -> dict[str, object]:
    """row ID 없이 커밋 가능한 split 집계만 반환한다."""

    return {
        "held_out_release": fold.held_out_release,
        "counts": {
            "train": len(fold.train_ids),
            "validation": len(fold.validation_ids),
            "test": len(fold.test_ids),
            "excluded_same_transcript": len(fold.excluded_same_transcript_ids),
        },
        "digest": fold.digest,
    }
