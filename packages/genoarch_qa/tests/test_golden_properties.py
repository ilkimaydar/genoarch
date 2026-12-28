"""Properties of the canonical hash and the field rules."""
from __future__ import annotations

import math

from genoarch_qa import golden
from genoarch_qa.models import FieldRule
from genoarch_schema.canonical import canonical_json, sha256_hex
from hypothesis import given
from hypothesis import strategies as st

json_scalars = st.one_of(st.none(), st.booleans(), st.integers(min_value=-10**12, max_value=10**12), st.floats(allow_nan=False, allow_infinity=False),
                         st.text(max_size=12))
json_values = st.recursive(json_scalars, lambda c: st.one_of(st.lists(c, max_size=4), st.dictionaries(st.text(min_size=1, max_size=6), c, max_size=4)),
                           max_leaves=12)
finite = st.floats(min_value=-1e6, max_value=1e6, allow_nan=False, allow_infinity=False)


@given(st.dictionaries(st.text(min_size=1, max_size=6), json_scalars, min_size=1, max_size=6), st.randoms(use_true_random=False))
def test_hash_ignores_key_order(doc, rnd):
    items = list(doc.items())
    rnd.shuffle(items)
    assert sha256_hex(dict(items)) == sha256_hex(doc)


@given(json_values)
def test_an_output_always_matches_its_own_hash(value):
    from genoarch_qa.models import GoldenCase

    from . import _helpers as h
    case = GoldenCase.model_validate(h.case(expected={"output_hash": sha256_hex({"v": value})}))
    assert golden.compare_case(case, {"v": value}).hash_match is True


@given(json_values)
def test_exact_matches_itself(value):
    rule = FieldRule(path="x", rule="exact", value=value)
    assert golden.check_field(rule, {"x": value}).ok


@given(json_values, json_values)
def test_exact_agrees_with_canonical_json(a, b):
    rule = FieldRule(path="x", rule="exact", value=a)
    assert golden.check_field(rule, {"x": b}).ok == (canonical_json(a) == canonical_json(b))


@given(finite, finite, st.floats(min_value=0, max_value=10, allow_nan=False))
def test_abs_tol_matches_the_definition_and_is_symmetric(a, b, tol):
    forward = golden.values_match("abs_tol", a, tol, b)[0]
    backward = golden.values_match("abs_tol", b, tol, a)[0]
    assert forward == backward == (abs(a - b) <= tol)


@given(finite, st.floats(min_value=0, max_value=10, allow_nan=False))
def test_abs_tol_always_accepts_the_same_number(a, tol):
    assert golden.values_match("abs_tol", a, tol, a)[0]


@given(finite, st.floats(min_value=1e-9, max_value=10, allow_nan=False))
def test_abs_tol_widens_with_the_tolerance(a, tol):
    b = a + tol * 0.5
    assert golden.values_match("abs_tol", a, tol, b)[0]
    assert golden.values_match("abs_tol", a, tol * 2, b)[0]


@given(st.lists(st.integers(min_value=0, max_value=50), unique=True, max_size=8), st.randoms(use_true_random=False))
def test_rank_set_ignores_order(items, rnd):
    shuffled = list(items)
    rnd.shuffle(shuffled)
    assert golden.values_match("rank_set", items, None, shuffled)[0]


@given(st.lists(st.integers(min_value=0, max_value=50), unique=True, min_size=1, max_size=8))
def test_rank_set_rejects_a_repeat_and_a_loss(items):
    assert not golden.values_match("rank_set", items, None, items + [items[0]])[0]
    assert not golden.values_match("rank_set", items, None, items[1:])[0]


@given(st.floats(allow_nan=True, allow_infinity=True))
def test_non_finite_numbers_never_pass_abs_tol(x):
    if not math.isfinite(x):
        assert not golden.values_match("abs_tol", 0.0, 1e300, x)[0]
