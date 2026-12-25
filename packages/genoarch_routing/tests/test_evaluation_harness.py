"""The metric arithmetic of S08 section 8 that needs no replay data (backlog task 13, offline part): alert burden, the permuted-null share, the permutation.

The functions take the alert records of a run as input. The run itself, a replay of dated releases for permuted-label null cases (task 12), is not built here,
so these tests use invented flags and say nothing about real cases. The 5% figure is a target of the specification, not a measurement.
"""

from __future__ import annotations

import copy

import numpy as np
import pytest
from genoarch_routing import (
    RoutingError,
    alert_burden,
    evaluation,
    independent_looks_false_alert,
    per_look_alpha,
    permute_labels,
    permuted_null_report,
)


def _cases(alerting, total=100, looks=36):
    """`total` null cases, the first `alerting` of them with one alert (at a different look each), the rest with none."""
    flags = {}
    for i in range(total):
        row = [False] * looks
        if i < alerting:
            row[i % looks] = True
        flags["null_%03d" % i] = row
    return flags


def test_the_burden_is_alerts_per_1000_case_cycles():
    assert alert_burden(3, 2000) == {"alerts": 3, "case_cycles": 2000, "per": 1000, "burden": 1.5}
    assert alert_burden(0, 5)["burden"] == 0.0
    assert alert_burden(1, 3)["burden"] == pytest.approx(333.3333333, rel=1e-6)  # a true division, not a floor
    assert alert_burden(4, 4)["burden"] == 1000.0  # every case-cycle alerting is the most there can be


def test_the_per_value_is_one_named_constant_and_another_value_changes_the_burden(monkeypatch):
    assert alert_burden(3, 2000)["burden"] == 1.5
    monkeypatch.setattr(evaluation, "BURDEN_PER", 100)
    assert alert_burden(3, 2000) == {"alerts": 3, "case_cycles": 2000, "per": 100, "burden": 0.15}


@pytest.mark.parametrize("alerts, cycles", [(-1, 10), (1, 0), (11, 10), (True, 10), (1, True), (1.5, 10), ("seven", 10), (None, 10), (1, "seven"), (1, None)])
def test_a_bad_burden_input_is_an_error_that_does_not_repeat_the_value(alerts, cycles):
    with pytest.raises(RoutingError) as caught:
        alert_burden(alerts, cycles)
    assert "seven" not in str(caught.value)


def test_the_share_of_null_cases_that_alert_at_least_once():
    out = permuted_null_report(_cases(4))
    assert (out["cases"], out["looks"], out["alerting_cases"], out["rate"]) == (100, 36, 4, 0.04)
    assert out["target"] == 0.05 and out["within_target"] is True
    assert "not a measurement" in out["note"]


def test_exactly_five_percent_is_within_the_target_and_six_is_not():
    assert permuted_null_report(_cases(5))["within_target"] is True
    assert permuted_null_report(_cases(6))["within_target"] is False


def test_a_case_that_alerts_twice_counts_once():
    out = permuted_null_report({"a": [True, True] + [False] * 34, "b": [False] * 36})
    assert out["alerting_cases"] == 1 and out["rate"] == 0.5


def test_only_the_first_looks_count():
    flags = {"a": [False] * 36 + [True], "b": [False] * 37}
    assert permuted_null_report(flags)["alerting_cases"] == 0
    assert permuted_null_report(flags, looks=37)["alerting_cases"] == 1


def test_no_case_or_a_case_with_too_few_flags_is_an_error():
    with pytest.raises(RoutingError):
        permuted_null_report({})
    with pytest.raises(RoutingError):
        permuted_null_report({"a": [False] * 35})
    for bad in (0, -1, True, 2.5, "36", None):
        with pytest.raises(RoutingError):
            permuted_null_report({"a": [False] * 36}, looks=bad)


def test_the_target_is_one_named_constant_and_another_value_moves_the_verdict(monkeypatch):
    assert permuted_null_report(_cases(8))["within_target"] is False
    monkeypatch.setattr(evaluation, "NULL_ALERT_TARGET", 0.10)
    out = permuted_null_report(_cases(8))
    assert out["within_target"] is True and out["target"] == 0.10


def test_the_report_leaves_its_input_alone():
    flags = _cases(3)
    before = copy.deepcopy(flags)
    permuted_null_report(flags)
    assert flags == before


def test_independent_looks_at_the_bonferroni_level_give_the_analytic_share_through_the_report():
    alpha = per_look_alpha(0.05, 36)
    draws = np.random.default_rng(evaluation.SPEC_SEED).random((5000, 36)) < alpha
    out = permuted_null_report({"c%04d" % i: row.tolist() for i, row in enumerate(draws)})
    analytic = independent_looks_false_alert(alpha, 36)
    standard_error = (analytic * (1.0 - analytic) / 5000) ** 0.5
    assert abs(out["rate"] - analytic) < 4 * standard_error and out["within_target"] is True


def test_the_label_permutation_keeps_the_labels_and_repeats_for_a_seed():
    labels = ["case_%d" % i for i in range(20)]
    one = permute_labels(labels)
    assert sorted(one) == sorted(labels) and one == permute_labels(labels) and one != labels
    assert permute_labels(labels, seed=1) != permute_labels(labels, seed=2)
    assert permute_labels(tuple(labels), seed=1) == permute_labels(labels, seed=1)
    assert labels == ["case_%d" % i for i in range(20)]
    assert permute_labels([]) == []
