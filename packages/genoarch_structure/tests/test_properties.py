"""Property tests (hypothesis): the numeric helpers keep their invariants over many generated inputs. Skipped where hypothesis is not installed."""

import math

from genoarch_structure.calibration import conformal_lower, fit_isotonic, interpolate
from genoarch_structure.geometry import lddt_ca
from hypothesis import given
from hypothesis import strategies as st

scores = st.lists(st.floats(min_value=0, max_value=1, allow_nan=False), min_size=1, max_size=60)
probs = st.floats(min_value=0, max_value=1, allow_nan=False)
alphas = st.floats(min_value=0.01, max_value=0.99, allow_nan=False)


@given(p=probs, residuals=scores, alpha=alphas)
def test_the_conformal_bound_is_between_zero_and_the_point_estimate(p, residuals, alpha):
    lower = conformal_lower(p, residuals, alpha)
    assert 0 <= lower <= p + 1e-12


@given(p=probs, residuals=scores, a=alphas, b=alphas)
def test_a_smaller_error_budget_never_gives_a_higher_lower_bound(p, residuals, a, b):
    low_alpha, high_alpha = sorted((a, b))
    assert conformal_lower(p, residuals, low_alpha) <= conformal_lower(p, residuals, high_alpha) + 1e-12


@given(p=probs, alpha=alphas)
def test_without_calibration_scores_the_bound_is_vacuous(p, alpha):
    assert conformal_lower(p, [], alpha) == 0


@given(st.lists(st.tuples(st.floats(min_value=0, max_value=100, allow_nan=False), st.integers(min_value=0, max_value=1)), min_size=2, max_size=80))
def test_the_isotonic_fit_is_non_decreasing_and_stays_inside_zero_and_one(points):
    knots = fit_isotonic([x for x, _ in points], [float(y) for _, y in points])
    values = [v for _, v in knots]
    assert all(b >= a - 1e-9 for a, b in zip(values, values[1:]))
    assert all(-1e-9 <= v <= 1 + 1e-9 for v in values)
    assert [x for x, _ in knots] == sorted(x for x, _ in knots)


@given(x=st.floats(min_value=-50, max_value=150, allow_nan=False), y=st.floats(min_value=-50, max_value=150, allow_nan=False))
def test_interpolation_of_increasing_knots_is_monotone_and_clipped(x, y):
    knots = [(0.0, 0.05), (50.0, 0.3), (90.0, 0.9), (100.0, 0.99)]
    lo, hi = sorted((x, y))
    low, high = interpolate(knots, lo), interpolate(knots, hi)
    assert 0.05 - 1e-12 <= low <= high + 1e-12
    assert high <= 0.99 + 1e-12


coordinate = st.floats(min_value=-30, max_value=30, allow_nan=False)


@given(st.lists(st.tuples(coordinate, coordinate, coordinate), min_size=2, max_size=25))
def test_lddt_of_a_structure_against_itself_is_one_wherever_it_is_defined(coords):
    from genoarch_structure.evidence import CaAtom, CaTable

    table = CaTable(atoms=[CaAtom(position=i + 1, aa="A", x=x, y=y, z=z) for i, (x, y, z) in enumerate(coords)])
    scores_by_position = lddt_ca(table, table)
    assert all(math.isclose(v, 1.0) for v in scores_by_position.values())
