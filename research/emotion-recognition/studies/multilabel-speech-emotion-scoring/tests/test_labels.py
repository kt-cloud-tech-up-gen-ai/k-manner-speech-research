import pytest

from k_manner_emotion.contract import AIHUB_PANEL, EMOTIONS, NEW_HUMAN_PANEL
from k_manner_emotion.labels import build_gold, gwet_ac1, quarantine_or_gold, raw_binary_agreement


def test_aihub_five_raters_create_soft_and_masked_hard_gold():
    record = build_gold(
        [{"angry"}, {"anger"}, {"sad"}, {"neutral"}, {"neutral"}],
        AIHUB_PANEL,
    )
    assert record.valid_raters == 5
    assert record.panel_name == "aihub263"
    assert record.vote_counts == (2, 1, 2, 0, 0, 0, 0)
    assert record.human_mean == (0.4, 0.2, 0.4, 0.0, 0.0, 0.0, 0.0)
    assert record.hard_gold == (
        "positive", "ambiguous", "positive", "negative", "negative", "negative", "negative"
    )
    assert record.hard_mask == (True, False, True, True, True, True, True)


def test_new_panel_allows_multilabel_and_neutral_coexistence():
    record = build_gold(
        [
            {"neutral", "happiness"},
            {"neutral", "happy"},
            {"happiness"},
            set(),
        ],
        NEW_HUMAN_PANEL,
    )
    assert record.vote_counts[EMOTIONS.index("neutral")] == 2
    assert record.vote_counts[EMOTIONS.index("happiness")] == 3
    assert sum(record.human_mean) == pytest.approx(1.25)


def test_different_panels_are_not_silently_pooled():
    with pytest.raises(ValueError, match="평가자 수"):
        build_gold([{"anger"}] * 9, AIHUB_PANEL)


def test_single_selection_panel_rejects_zero_or_multiple_choices():
    selections = [{"anger"}] * 4 + [set()]
    with pytest.raises(ValueError, match="단일선택"):
        build_gold(selections, AIHUB_PANEL)
    selections[-1] = {"anger", "fear"}
    with pytest.raises(ValueError, match="단일선택"):
        build_gold(selections, AIHUB_PANEL)


def test_invalid_panel_is_quarantined_not_coerced_to_zero():
    gold, quarantine = quarantine_or_gold("item-1", [{"bogus"}] * 5, AIHUB_PANEL)
    assert gold is None
    assert quarantine is not None
    assert quarantine.reason == "invalid_panel"
    assert "허용되지 않은" in quarantine.detail


def test_raw_agreement_and_gwet_are_bounded_for_non_degenerate_fixture():
    records = [
        [{"anger"}, {"anger"}, {"anger"}, {"neutral"}, {"neutral"}],
        [{"sadness"}, {"sadness"}, {"neutral"}, {"neutral"}, {"neutral"}],
    ]
    raw = raw_binary_agreement(records, AIHUB_PANEL)
    ac1 = gwet_ac1(records, AIHUB_PANEL)
    assert set(raw) == set(EMOTIONS)
    assert all(0 <= value <= 1 for value in raw.values())
    assert all(-1 <= value <= 1 for value in ac1.values())
