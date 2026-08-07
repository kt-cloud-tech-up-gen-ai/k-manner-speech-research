import random

import pytest

from k_manner_emotion.contract import SourceKind, UsageTier
from k_manner_emotion.splits import (
    ManifestRecord,
    build_release_folds,
    normalize_transcript,
    public_fold_summary,
)


def _records():
    rows = []
    for release in ("release_4", "release_5", "release_5_2"):
        for index in range(8):
            rows.append(
                ManifestRecord(
                    item_id=f"{release}-{index}",
                    release=release,
                    transcript=f"{release} 문장 {index}",
                    audio_sha256=f"sha-{release}-{index}",
                    usage_tier=UsageTier.RESEARCH_RESTRICTED,
                )
            )
    rows.extend(
        [
            ManifestRecord(
                item_id="dup-r4",
                release="release_4",
                transcript=" 같은 문장! ",
                audio_sha256="sha-dup-r4",
                usage_tier=UsageTier.RESEARCH_RESTRICTED,
            ),
            ManifestRecord(
                item_id="dup-r5",
                release="release_5",
                transcript="같은  문장",
                audio_sha256="sha-dup-r5",
                usage_tier=UsageTier.RESEARCH_RESTRICTED,
            ),
            ManifestRecord(
                item_id="tts-1",
                release="synthetic",
                transcript="합성 문장",
                audio_sha256="sha-tts",
                usage_tier=UsageTier.COMMERCIAL_COMPATIBLE,
                source_kind=SourceKind.SYNTHETIC,
            ),
        ]
    )
    return rows


def test_normalize_transcript_korean_spacing_and_punctuation():
    assert normalize_transcript("  같은　문장?!  ") == "같은 문장"
    assert normalize_transcript("“같은 문장”") == "같은 문장"


def test_three_release_folds_are_deterministic_and_synthetic_train_only():
    rows = _records()
    expected = build_release_folds(rows)
    shuffled = list(rows)
    random.Random(916).shuffle(shuffled)
    actual = build_release_folds(shuffled)
    assert [fold.digest for fold in actual] == [fold.digest for fold in expected]
    assert {fold.held_out_release for fold in actual} == {"release_4", "release_5", "release_5_2"}
    assert all("tts-1" in fold.train_ids for fold in actual)
    assert all("tts-1" not in fold.validation_ids + fold.test_ids for fold in actual)
    assert len({item for fold in actual for item in fold.test_ids}) == 26


def test_test_transcript_wins_and_cross_release_duplicate_is_excluded():
    folds = build_release_folds(_records())
    r4 = next(fold for fold in folds if fold.held_out_release == "release_4")
    assert "dup-r4" in r4.test_ids
    assert "dup-r5" in r4.excluded_same_transcript_ids
    assert "dup-r5" not in r4.train_ids + r4.validation_ids


def test_public_summary_contains_no_row_level_ids_or_transcripts():
    summary = public_fold_summary(build_release_folds(_records())[0])
    rendered = str(summary)
    assert "train_ids" not in rendered
    assert "release_4-0" not in rendered
    assert "같은 문장" not in rendered
    assert summary["counts"]["train"] > 0


def test_cross_release_audio_checksum_fails_fast():
    rows = _records()
    rows[0] = ManifestRecord(
        item_id=rows[0].item_id,
        release=rows[0].release,
        transcript=rows[0].transcript,
        audio_sha256=rows[8].audio_sha256,
        usage_tier=rows[0].usage_tier,
    )
    with pytest.raises(ValueError, match="release 경계"):
        build_release_folds(rows)


def test_synthetic_with_test_transcript_is_excluded_from_that_fold():
    rows = _records()
    rows.append(
        ManifestRecord(
            item_id="tts-leak",
            release="synthetic",
            transcript="release_4 문장 0",
            audio_sha256="sha-tts-leak",
            usage_tier=UsageTier.COMMERCIAL_COMPATIBLE,
            source_kind=SourceKind.SYNTHETIC,
        )
    )
    fold = next(
        fold for fold in build_release_folds(rows) if fold.held_out_release == "release_4"
    )
    assert "tts-leak" not in fold.train_ids
    assert "tts-leak" in fold.excluded_same_transcript_ids
