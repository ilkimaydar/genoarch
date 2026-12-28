"""Threshold selection on synthetic calibration cases (fixed-sequence testing); no real data."""
import numpy as np
import pytest
from genoarch_reconcile.calibration import CalibrationCase, select_threshold


def synthetic(n, seed, calibrated=True, one_per_article=True):
    rng = np.random.default_rng(seed)
    conf = rng.uniform(0.5, 1.0, n)
    p_wrong = (1.0 - conf) if calibrated else np.clip(1.0 - conf + 0.25, 0, 1)
    wrong = rng.uniform(size=n) < p_wrong
    return [CalibrationCase(article=f"A{i // (1 if one_per_article else 3)}", confidence=float(c), wrong=bool(w)) for i, (c, w) in enumerate(zip(conf, wrong))]


GRID = [round(0.5 + 0.01 * k, 2) for k in range(0, 50)]


@pytest.mark.parametrize(("method", "n", "alpha"), [("binomial", 3000, 0.10), ("hoeffding", 8000, 0.20)])
def test_selected_threshold_controls_realised_risk_on_fresh_synthetic_data(method, n, alpha):
    grid = [g for g in GRID if 0.8 <= g <= (0.99 if method == "binomial" else 0.9)]  # the strict end needs power, so Hoeffding starts lower
    sel = select_threshold(synthetic(n, 1), alpha, grid, method=method)
    assert sel.tau is not None and sel.steps[0].accepted
    rng = np.random.default_rng(2)
    conf = rng.uniform(0.5, 1.0, 60000)
    wrong = rng.uniform(size=conf.size) < (1.0 - conf)  # the same calibrated generator as `synthetic`, on fresh draws
    answered = conf >= sel.tau
    assert answered.any() and wrong[answered].mean() <= alpha


def test_a_miscalibrated_model_gets_no_threshold_at_a_tight_budget_and_the_gate_would_fail_closed():
    sel = select_threshold(synthetic(5000, 3, calibrated=False), 0.02, [g for g in GRID if g >= 0.8], method="binomial")
    assert sel.tau is None and not sel.steps[0].accepted


def test_steps_stop_at_the_first_rejection_and_run_from_strict_to_loose():
    sel = select_threshold(synthetic(3000, 4), 0.10, GRID, method="binomial")
    taus = [s.tau for s in sel.steps]
    assert taus == sorted(taus, reverse=True) and sel.steps[-1].accepted is False
    assert all(s.accepted for s in sel.steps[:-1]) and sel.tau == min(s.tau for s in sel.steps if s.accepted)


def test_hoeffding_needs_many_articles_so_a_small_set_gets_no_threshold():
    sel = select_threshold(synthetic(500, 5), 0.10, [0.9, 0.8], method="hoeffding")
    assert sel.tau is None


def test_the_article_not_the_case_is_the_unit_for_the_binomial_bound():
    many = synthetic(900, 6, one_per_article=False)
    assert len({c.article for c in many}) == 300
    sel = select_threshold(many, 0.10, [0.95], method="binomial")
    assert sel.steps[0].n_answered <= 300


def test_empty_input_is_not_accepted():
    for method in ("binomial", "hoeffding"):
        assert select_threshold([], 0.1, [0.9], method=method).tau is None
