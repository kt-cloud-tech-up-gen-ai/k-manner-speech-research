import pytest

from k_manner_emotion.contract import UsageTier
from k_manner_emotion.gates import TimelineEvidence, disk_headroom_ok, final_status, timeline_status
from k_manner_emotion.provenance import (
    DatasetLineage,
    ModelLineage,
    assert_commercial_export,
)
from k_manner_emotion.tracking import CostEntry, budget_status


def _dataset(tier=UsageTier.COMMERCIAL_COMPATIBLE, *, train=True, evaluate=True):
    return DatasetLineage("fixture", "v1", tier, train, evaluate, "sha256")


def _model(parent_tiers=()):
    return ModelLineage("encoder", "rev", "apache-2.0", True, parent_tiers)


def test_restricted_data_or_parent_checkpoint_blocks_commercial_export():
    with pytest.raises(ValueError, match="상업 학습 불가"):
        assert_commercial_export([_dataset(UsageTier.RESEARCH_RESTRICTED)], [_dataset()], _model())
    with pytest.raises(ValueError, match="parent checkpoint"):
        assert_commercial_export(
            [_dataset()], [_dataset()], _model((UsageTier.RESEARCH_RESTRICTED,))
        )


def test_commercial_export_requires_permitted_human_evaluation_data():
    with pytest.raises(ValueError, match="상업 평가 불가"):
        assert_commercial_export([_dataset()], [_dataset(evaluate=False)], _model())
    assert_commercial_export([_dataset()], [_dataset()], _model())


def test_timeline_gate_defers_without_all_seven_emotions_support():
    evidence = TimelineEvidence(
        korean_native_audio=True,
        timestamp_resolution_sec=1.0,
        changing_files=50,
        timed_positive_per_emotion={"anger": 20},
        compatible_license=True,
        leak_free_split_possible=True,
    )
    assert timeline_status(evidence)[0] == "deferred"
    eligible = TimelineEvidence(
        korean_native_audio=True,
        timestamp_resolution_sec=1.0,
        changing_files=50,
        timed_positive_per_emotion={
            emotion: 20
            for emotion in ("anger", "sadness", "neutral", "happiness", "fear", "disgust", "surprise")
        },
        compatible_license=True,
        leak_free_split_possible=True,
    )
    assert timeline_status(eligible)[0] == "go"
    assert timeline_status(
        TimelineEvidence(True, 2.0, 50, {"anger": 20}, True, True)
    )[0] == "deferred"


def test_disk_and_final_gates_do_not_relax_requirements():
    assert disk_headroom_ok(required_model_bytes=100, working_set_bytes=100, available_bytes=221)
    assert not disk_headroom_ok(required_model_bytes=100, working_set_bytes=100, available_bytes=220)
    assert final_status({"metric": True, "license": False}) == "research-complete/model-not-approved"
    assert final_status({"metric": True, "license": True}) == "release-approved"


def test_budget_thresholds_are_hard_stops():
    open_state = budget_status([CostEntry("gpu", 159_999, "pilot", "2026-08-04")])
    assert open_state["state"] == "open"
    assert budget_status([CostEntry("gpu", 160_000, "pilot", "2026-08-04")])["state"] == "final-runs-only"
    assert budget_status([CostEntry("gpu", 180_000, "pilot", "2026-08-04")])["state"] == "locked-evaluation-only"
    assert budget_status([CostEntry("gpu", 200_000, "pilot", "2026-08-04")])["state"] == "hard-stop"
