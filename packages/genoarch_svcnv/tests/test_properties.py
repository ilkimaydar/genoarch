"""Property tests (hypothesis): the interval index and the exact overlap test against brute force, the rubric against the spec's reference script,
determinism of the parsers."""

from fractions import Fraction

import pytest

pytest.importorskip("hypothesis")
from genoarch_svcnv.intervals import IntervalIndex, reciprocal_ok  # noqa: E402
from genoarch_svcnv.parse_cnv import parse_cnv_table  # noqa: E402
from genoarch_svcnv.parse_vcf import parse_sv_vcf  # noqa: E402
from genoarch_svcnv.rubric import score, tier  # noqa: E402
from hypothesis import given, settings  # noqa: E402
from hypothesis import strategies as st  # noqa: E402

from ._helpers import oracle_module  # noqa: E402

ORACLE = oracle_module()

interval = st.tuples(st.integers(1, 5000), st.integers(0, 3000)).map(lambda t: (t[0], t[0] + t[1]))  # 1-based closed, end >= start


@settings(max_examples=150, deadline=None)
@given(st.lists(interval, max_size=25), interval)
def test_interval_index_equals_brute_force(items, query):
    index = IntervalIndex([(s, e, i) for i, (s, e) in enumerate(items)])
    found = sorted(index.query(*query))
    brute = sorted(i for i, (s, e) in enumerate(items) if s <= query[1] and e >= query[0])
    assert found == brute


@settings(max_examples=200, deadline=None)
@given(interval, interval, st.sampled_from([0.5, 0.8, 0.9, 1.0]))
def test_reciprocal_overlap_is_exact(a, b, minimum):
    shared = max(0, min(a[1], b[1]) - max(a[0], b[0]) + 1)
    threshold = Fraction(str(minimum))
    brute = shared > 0 and Fraction(shared, a[1] - a[0] + 1) >= threshold and Fraction(shared, b[1] - b[0] + 1) >= threshold
    assert reciprocal_ok(a[0], a[1], b[0], b[1], minimum) == brute
    assert reciprocal_ok(a[0], a[1], b[0], b[1], minimum) == reciprocal_ok(b[0], b[1], a[0], a[1], minimum)


@settings(max_examples=200, deadline=None)
@given(st.sampled_from(["loss", "gain"]), st.lists(st.sampled_from(sorted(ORACLE.LOSS_S2)), unique=True, max_size=4), st.integers(0, 60))
def test_rubric_equals_the_reference_for_loss(kind, codes, genes):
    table = ORACLE.LOSS_S2 if kind == "loss" else ORACLE.GAIN_S2
    codes = [c for c in codes if c in table]
    assert score(kind, codes, genes) == ORACLE.score(kind, codes, genes)


@given(st.integers(-400, 400))
def test_tier_equals_the_reference_everywhere(points):
    assert tier(points) == ORACLE.tier(points)


@settings(max_examples=100, deadline=None)
@given(st.text(max_size=300))
def test_the_parsers_never_raise_on_arbitrary_text_and_are_deterministic(text):
    for parse in (lambda t: parse_sv_vcf(t, caller="c", roles={"proband": "P"}), lambda t: parse_cnv_table(t, caller="c", coords="bed0")):
        first, second = parse(text), parse(text)
        assert first.calls == second.calls and [d.code for d in first.drops] == [d.code for d in second.drops]
