"""Selective-prediction arithmetic, including the reproduction of the S01 section 8 table from the published reliability bins."""
import json
import math

import pytest
from conftest import REAL_RELIABILITY
from genoarch_phenotyping import constants as C
from genoarch_phenotyping.selective import best_proceed_rate, binom_cdf, clopper_pearson_upper, fixed_sequence_stop, selective_table

S01_TABLE = [  # threshold, proceed rate, risk, upper bound: the five rows printed in S01 section 8
    (0.0, 1.000, 0.387, 0.397), (0.3, 0.583, 0.137, 0.146), (0.5, 0.479, 0.090, 0.099), (0.7, 0.390, 0.050, 0.058), (0.9, 0.285, 0.031, 0.038),
]


def bins():
    if not REAL_RELIABILITY.exists():
        pytest.skip("web/data/eval_reliability.json not present")
    return json.loads(REAL_RELIABILITY.read_text())["reliability_10"]


def test_the_binomial_cdf_matches_a_direct_sum():
    for n, k, p in ((10, 3, 0.4), (25, 0, 0.1), (25, 25, 0.9), (7, 2, 0.5)):
        direct = sum(math.comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k + 1))
        assert binom_cdf(k, n, p) == pytest.approx(direct, rel=1e-12)
    assert binom_cdf(-1, 5, 0.5) == 0.0 and binom_cdf(5, 5, 0.5) == 1.0 and binom_cdf(0, 5, 0.0) == 1.0


def test_the_bound_with_no_failures_is_the_closed_form():
    assert clopper_pearson_upper(0, 100) == pytest.approx(1 - 0.05 ** (1 / 100), abs=1e-9)


def test_the_bound_matches_a_published_value():
    assert clopper_pearson_upper(1, 10) == pytest.approx(0.3942, abs=5e-4)  # one-sided 95% upper bound for 1 failure in 10


def test_the_bound_is_one_when_everything_failed_or_nothing_was_tested():
    assert clopper_pearson_upper(5, 5) == 1.0 and clopper_pearson_upper(0, 0) == 1.0


def test_the_bound_exceeds_the_observed_rate_and_shrinks_with_more_cases():
    assert clopper_pearson_upper(10, 100) > 0.10 > 0
    assert clopper_pearson_upper(100, 1000) < clopper_pearson_upper(10, 100)


def test_the_bound_confidence_is_the_spec_value():
    assert C.BOUND_CONFIDENCE == 0.95


@pytest.mark.parametrize("row", S01_TABLE)
def test_the_s01_selective_table_is_reproduced_from_the_reliability_bins(row):
    threshold, proceed, risk, upper = row
    got = next(r for r in selective_table(bins(), [threshold]))
    assert (round(got["proceed_rate"], 3), round(got["risk"], 3), round(got["upper_bound"], 3)) == (proceed, risk, upper)


def test_the_best_proceed_rates_at_the_two_budgets_are_the_spec_values():
    rows = selective_table(bins(), [round(i / 10, 1) for i in range(10)])
    assert round(best_proceed_rate(rows, 0.10), 3) == 0.479 and round(best_proceed_rate(rows, 0.05), 3) == 0.344
    assert best_proceed_rate(rows, 0.001) == 0.0


def test_the_reliability_bins_are_the_headline_numbers_and_the_strict_pair_travels_with_them():
    assert "case's own paper in the index" in C.EVIDENCE_PAIR and "0.613" in C.EVIDENCE_PAIR
    assert "0.232" in C.EVIDENCE_PAIR and "0.175 to 0.284" in C.EVIDENCE_PAIR and "0.305" in C.EVIDENCE_PAIR and "E0b" in C.EVIDENCE_PAIR


def test_the_table_of_an_empty_tail_does_not_divide_by_zero():
    rows = selective_table([{"bin": [0.0, 0.5], "n": 10, "accuracy": 0.5}], [0.9])
    assert rows[0]["proceed_rate"] == 0.0 and rows[0]["risk"] == 0.0 and rows[0]["upper_bound"] == 1.0


def test_fixed_sequence_stops_before_the_first_setting_over_budget():
    counts = [(500, 5), (700, 12), (900, 40), (1000, 90)]  # strictest to loosest
    stop = fixed_sequence_stop(counts, budget=0.05)
    assert stop == 2 and clopper_pearson_upper(40, 900) <= 0.07
    assert fixed_sequence_stop(counts, budget=0.5) == 4 and fixed_sequence_stop([(50, 20)], budget=0.05) == 0
    assert fixed_sequence_stop([], budget=0.05) == 0
