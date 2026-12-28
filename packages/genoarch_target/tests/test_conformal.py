"""Class-conditional split conformal arithmetic (S09 section 4 and 5; AT2 band)."""

import math

import pytest
from genoarch_target import conformal


@pytest.mark.parametrize(("alpha", "n"), [(0.05, 19), (0.10, 9), (0.20, 4), (0.25, 3), (0.5, 1)])
def test_minimum_calibration_count(alpha, n):
    assert conformal.min_calibration_n(alpha) == n
    brute = min(m for m in range(1, 400) if conformal.quantile_index(m, alpha) <= m)
    assert brute == n


def _exact_index(n: int, percent: int) -> int:
    """ceil((n + 1)(100 - percent) / 100) in whole numbers: the S09 section 4 rank for alpha = percent / 100, with no rounding step."""
    return -(-((n + 1) * (100 - percent)) // 100)


def test_quantile_index_is_the_exact_rank_for_every_whole_percent_alpha():
    """VER16-14: float math.ceil((n + 1) * (1 - alpha)) gave one rank too high for 231 of the 39,600 pairs below; the rule is exact."""
    wrong = [(percent, n) for percent in range(1, 100) for n in range(1, 401) if conformal.quantile_index(n, percent / 100) != _exact_index(n, percent)]
    assert wrong == []


def test_quantile_index_for_the_example_of_the_finding():
    # 150 * 0.82 is exactly 123; the float product is slightly above 123 and used to give 124
    assert conformal.quantile_index(149, 0.18) == 123


def test_the_minimum_count_and_the_rank_agree_for_every_whole_percent_alpha():
    """A threshold is finite exactly when the rank fits inside the sample: rank <= n holds for n at or above the minimum count and for no smaller n."""
    for percent in range(1, 100):
        alpha = percent / 100
        floor = conformal.min_calibration_n(alpha)
        assert all((conformal.quantile_index(n, alpha) <= n) == (n >= floor) for n in range(1, 401)), percent


def test_qhat_is_infinite_below_the_minimum_and_an_order_statistic_above_it():
    assert conformal.qhat([0.1] * 8, 0.10) == math.inf
    scores = [i / 100 for i in range(1, 10)]
    assert conformal.qhat(scores, 0.10) == 0.09
    assert conformal.qhat([0.9, 0.1, 0.5, 0.3, 0.7, 0.2, 0.4, 0.6, 0.8, 0.05], 0.10) == 0.9


def test_prediction_set_keeps_a_class_when_one_minus_p_is_at_most_q():
    q = {"LoF": 0.62, "GoF": 0.78, "DN": 0.81}
    assert conformal.prediction_set({"LoF": 0.55, "GoF": 0.40, "DN": 0.05}, q) == {"LoF", "GoF"}
    assert conformal.prediction_set({"LoF": 0.9, "GoF": 0.05, "DN": 0.05}, q) == {"LoF"}
    assert conformal.prediction_set({"LoF": 0.1, "GoF": 0.1, "DN": 0.1}, {"LoF": 0.5}) == {
        "GoF",
        "DN",
    }  # a missing threshold is infinite: kept; LoF has 1 - p = 0.9 > 0.5


def test_calibrate_returns_counts_and_thresholds_per_class():
    n_cal, q_hat = conformal.calibrate({"LoF": [i / 20 for i in range(1, 21)], "GoF": [0.2, 0.3]}, 0.10)
    assert n_cal == {"LoF": 20, "GoF": 2, "DN": 0} and q_hat["GoF"] == math.inf and q_hat["DN"] == math.inf and q_hat["LoF"] < math.inf
    assert conformal.too_small_classes(n_cal, 0.10) == ["GoF", "DN"]


def test_coverage_floor_matches_the_s09_formula():
    assert conformal.coverage_floor(0.10, 50) == pytest.approx(1 - 0.10 - 2 * math.sqrt(0.10 * 0.90 / 50))
    assert conformal.coverage_floor(0.10, 1000) > conformal.coverage_floor(0.10, 50)
    with pytest.raises(ValueError):
        conformal.coverage_floor(0.1, 0)
    with pytest.raises(ValueError):
        conformal.min_calibration_n(1.0)
