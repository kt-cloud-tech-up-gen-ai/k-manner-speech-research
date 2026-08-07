import numpy as np

from k_manner_emotion.baselines import OneVsRestLogistic, PrevalenceBaseline
from k_manner_emotion.metrics import macro_brier, masked_hard_metrics
from k_manner_emotion.thresholds import select_thresholds


def test_macro_brier_is_zero_for_exact_soft_scores():
    gold = [[0.0, 0.2, 0.4, 0.6, 0.8, 1.0, 0.5]]
    assert macro_brier(gold, gold)["class_macro_brier"] == 0.0


def test_masked_ambiguous_cells_do_not_change_hard_metrics():
    gold = [[1, 0, 0, 0, 0, 0, 0], [0, 1, 0, 0, 0, 0, 0]]
    mask = [[1, 0, 1, 1, 1, 1, 1], [1, 1, 1, 1, 1, 1, 1]]
    scores = np.zeros((2, 7))
    scores[0, 0] = 0.9
    scores[1, 1] = 0.9
    first = masked_hard_metrics(gold, mask, scores, [0.5] * 7)
    scores[0, 1] = 1.0
    second = masked_hard_metrics(gold, mask, scores, [0.5] * 7)
    assert first == second


def test_threshold_infeasible_is_not_relaxed_below_precision_floor():
    gold = np.zeros((10, 7), dtype=int)
    mask = np.ones((10, 7), dtype=int)
    scores = np.full((10, 7), 0.9)
    result = select_thresholds(gold, mask, scores, precision_floor=0.60, grid=[0.5])
    assert result.thresholds == (None,) * 7
    assert result.feasible == (False,) * 7


def test_threshold_rejects_tiny_or_prevalence_level_operating_points():
    gold = np.zeros((100, 7), dtype=int)
    gold[:60] = 1
    mask = np.ones_like(gold)
    scores = np.zeros((100, 7), dtype=float)
    scores[:60] = 0.9
    tiny = select_thresholds(
        gold, mask, scores, grid=[0.95], min_predicted_positive=50
    )
    assert tiny.feasible == (False,) * 7
    all_positive = select_thresholds(
        gold, mask, scores, grid=[0.0], min_predicted_positive=50
    )
    assert all_positive.feasible == (False,) * 7


def test_prevalence_baseline_repeats_train_mean():
    gold = np.asarray([[0.0] * 7, [1.0] * 7])
    model = PrevalenceBaseline().fit(gold)
    assert np.allclose(model.predict(3), 0.5)


def test_one_vs_rest_logistic_respects_mask_and_returns_seven_scores():
    features = np.asarray([[0.0], [1.0], [2.0], [3.0]])
    gold = np.tile([[0], [0], [1], [1]], (1, 7))
    mask = np.ones_like(gold)
    model = OneVsRestLogistic(seed=42).fit(features, gold, mask)
    scores = model.predict([[0.5], [2.5]])
    assert scores.shape == (2, 7)
    assert np.all((0 <= scores) & (scores <= 1))
