"""Property tests (hypothesis, synthetic numbers only): probabilities sum to one with the NOTA mass, and the 5b measures agree at T = 1 and stay in range."""
import math

import numpy as np
import pytest

hypothesis = pytest.importorskip("hypothesis", reason="hypothesis is a test extra; the example-based tests cover the same rules without it")
from genoarch_reconcile import eig_bayes, eig_s05, softmax  # noqa: E402
from genoarch_reconcile.reconcile import entropy_bits  # noqa: E402
from hypothesis import given, settings  # noqa: E402
from hypothesis import strategies as st  # noqa: E402

scores = st.lists(st.floats(min_value=-30, max_value=30, allow_nan=False), min_size=1, max_size=8)
temps = st.floats(min_value=0.25, max_value=8.0, allow_nan=False)


@settings(max_examples=60, deadline=None)
@given(scores, temps, st.floats(min_value=-5, max_value=5, allow_nan=False))
def test_posteriors_and_the_nota_mass_sum_to_one(hyp, temperature, nota):
    probs = softmax(hyp + [nota], temperature)
    assert abs(sum(probs) - 1.0) < 1e-9 and all(0.0 <= p <= 1.0 for p in probs)


@st.composite
def tables(draw):
    n_cols = draw(st.integers(min_value=2, max_value=5))
    n_out = draw(st.integers(min_value=2, max_value=4))
    raw = np.array(draw(st.lists(st.lists(st.floats(min_value=0.02, max_value=1.0), min_size=n_cols, max_size=n_cols), min_size=n_out, max_size=n_out)))
    return raw / raw.sum(axis=0, keepdims=True)


@settings(max_examples=60, deadline=None)
@given(tables(), st.data())
def test_at_t1_the_s05_gain_equals_the_bayes_gain_and_both_stay_in_range(table, data):
    n_cols = table.shape[1]
    s = data.draw(st.lists(st.floats(min_value=-4, max_value=4), min_size=n_cols - 1, max_size=n_cols - 1)) + [0.0]  # the last column is NOTA, fixed at 0
    prior = entropy_bits(softmax(s, 1.0))
    a, b = eig_s05(s, 1.0, table), eig_bayes(s, 1.0, table)
    assert abs(a - b) < 1e-9 and -1e-9 <= b <= prior + 1e-9


@settings(max_examples=40, deadline=None)
@given(tables(), temps, st.data())
def test_both_gains_are_finite_at_any_temperature_and_the_bayes_gain_is_not_negative(table, temperature, data):
    n_cols = table.shape[1]
    s = data.draw(st.lists(st.floats(min_value=-4, max_value=4), min_size=n_cols - 1, max_size=n_cols - 1)) + [0.0]
    assert math.isfinite(eig_s05(s, temperature, table)) and eig_bayes(s, temperature, table) >= -1e-9
