"""The look-correlation evaluation (S08 section 5, backlog task 13, synthetic part): a seeded AR(1) null against the spec's recorded figures."""

from __future__ import annotations

import math

import pytest
from genoarch_routing import RoutingError, ar1_false_alert_rate, independent_looks_false_alert, normal_isf, per_look_alpha

# Recorded in S08_examples/s08_synthetic_checks.out.txt (N = 200000 paths, 36 looks, seed 20261223), as the spec quotes them in section 5.
SPEC_PER_LOOK_002 = {0.0: 0.5175, 0.5: 0.449, 0.9: 0.2055, 0.99: 0.0602}
SPEC_BONFERRONI = {0.0: 0.0494, 0.5: 0.0457, 0.9: 0.0231, 0.99: 0.0057}


def test_the_inverse_normal_tail_against_known_quantiles():
    assert abs(normal_isf(0.5)) < 1e-9
    assert abs(normal_isf(0.025) - 1.959964) < 1e-5
    assert abs(normal_isf(0.02) - 2.054) < 1e-3 and abs(normal_isf(0.05 / 36) - 2.991) < 1e-3  # the z values printed in the spec check
    assert abs(normal_isf(0.9) + normal_isf(0.1)) < 1e-9
    for bad in (0.0, 1.0, -0.1, 1.5):
        with pytest.raises(RoutingError):
            normal_isf(bad)


def test_independent_looks_match_the_analytic_value_within_four_standard_errors():
    out = ar1_false_alert_rate(0.02, 0.0, n_paths=20000)
    analytic = independent_looks_false_alert(0.02, 36)
    assert abs(out["rate"] - analytic) < 4 * out["standard_error"] + 1e-9 and abs(analytic - 0.5168) < 1e-4


@pytest.mark.parametrize("rho", sorted(SPEC_PER_LOOK_002))
def test_the_per_look_level_of_0_02_follows_the_figures_recorded_in_the_spec(rho):
    out = ar1_false_alert_rate(0.02, rho, n_paths=20000)
    assert abs(out["rate"] - SPEC_PER_LOOK_002[rho]) < 4 * out["standard_error"] + 0.005


@pytest.mark.parametrize("rho", sorted(SPEC_BONFERRONI))
def test_the_bonferroni_level_keeps_the_case_budget_at_every_correlation(rho):
    out = ar1_false_alert_rate(per_look_alpha(0.05, 36), rho, n_paths=20000)
    assert out["rate"] < 0.05 + 4 * out["standard_error"]  # alpha_case is a ceiling that the union bound guarantees
    assert abs(out["rate"] - SPEC_BONFERRONI[rho]) < 4 * out["standard_error"] + 0.003


def test_a_higher_correlation_gives_fewer_cases_that_ever_alert_and_the_run_is_repeatable():
    rates = [ar1_false_alert_rate(0.02, rho, n_paths=5000)["rate"] for rho in (0.0, 0.5, 0.9, 0.99)]
    assert rates == sorted(rates, reverse=True) and rates[0] > 0.4 > rates[-1]
    assert ar1_false_alert_rate(0.02, 0.5, n_paths=2000, seed=7) == ar1_false_alert_rate(0.02, 0.5, n_paths=2000, seed=7)
    assert ar1_false_alert_rate(0.02, 0.5, n_paths=2000, seed=7) != ar1_false_alert_rate(0.02, 0.5, n_paths=2000, seed=8)


def test_one_look_is_the_single_look_level():
    out = ar1_false_alert_rate(0.1, 0.9, looks=1, n_paths=20000)
    assert abs(out["rate"] - 0.1) < 4 * out["standard_error"] and math.isclose(out["threshold_z"], normal_isf(0.1), abs_tol=1e-6)


def test_bad_arguments_are_errors():
    for kwargs in (dict(rho=-0.1), dict(rho=1.0), dict(rho=0.5, looks=0), dict(rho=0.5, n_paths=0)):
        with pytest.raises(RoutingError):
            ar1_false_alert_rate(0.02, **kwargs)
