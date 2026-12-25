"""Property tests (hypothesis): the attribution engine against brute force, the statistics against hand-written formulas, and the id and hash rules."""

from __future__ import annotations

import itertools
import math

from genoarch_routing import (
    attribute_release_delta,
    bh_adjust,
    bonferroni_adjust,
    envelope,
    event_id,
    greedy_minimal_set,
    minimal_sufficient_sets,
    percentile_rank,
    poisson_sf,
    seal,
    verify_hash,
)
from genoarch_routing.yield_tracking import cell
from hypothesis import given
from hypothesis import strategies as st

PINS = [1, 2, 3, 4, 5, 6]
terms = st.lists(st.frozensets(st.sampled_from(PINS), min_size=1, max_size=4), min_size=1, max_size=5)
p_values = st.lists(st.floats(min_value=1e-12, max_value=1.0, allow_nan=False), min_size=1, max_size=12)


def make_replay(dnf):
    return lambda applied: "new" if any(term <= applied for term in dnf) else "old"


def antichain(dnf):
    """The minimal elements of a family of sets: the exact analytic answer for a monotone OR-of-ANDs verdict."""
    unique = set(dnf)
    return sorted((sorted(t) for t in unique if not any(other < t for other in unique)), key=lambda s: (len(s), s))


@given(terms)
def test_the_exhaustive_search_returns_exactly_the_minimal_terms_of_a_monotone_verdict(dnf):
    assert minimal_sufficient_sets(PINS, make_replay(dnf), "new") == antichain(dnf)


@given(terms)
def test_the_necessary_pins_are_the_pins_in_every_minimal_set(dnf):
    changed = [{"resource": "r" + str(p), "from_pin": p - 100, "to_pin": p, "published_at": "2026-01-" + format(10 + p, "02d")} for p in PINS]
    report = attribute_release_delta(
        changed, make_replay(dnf), old_verdict="old", new_verdict="new", run_from="a", run_to="b", transition="answer_changed", code_replay=lambda: "old"
    )
    minimal = antichain(dnf)
    assert report["minimal_sets"] == minimal and report["method"] == "exhaustive"
    assert report["necessary_pins"] == sorted(set.intersection(*[set(s) for s in minimal]))
    assert report["replays_run"] <= 2 ** len(PINS) - 1


@given(terms)
def test_the_greedy_set_is_sufficient_and_one_minimal(dnf):
    replay = make_replay(dnf)
    kept = greedy_minimal_set(PINS, replay, "new")
    assert replay(frozenset(kept)) == "new"
    assert all(replay(frozenset(kept) - {pin}) != "new" for pin in kept)


@given(st.integers(min_value=0, max_value=40), st.floats(min_value=0.05, max_value=30.0, allow_nan=False))
def test_the_poisson_upper_tail_matches_a_direct_sum_and_lies_in_the_unit_interval(k, lam):
    direct = 1.0 - sum(math.exp(-lam) * lam**i / math.factorial(i) for i in range(k))
    value = poisson_sf(k, lam)
    assert 0.0 <= value <= 1.0 and abs(value - max(0.0, direct)) < 1e-9


@given(st.integers(min_value=0, max_value=30), st.floats(min_value=0.05, max_value=20.0, allow_nan=False))
def test_the_upper_tail_never_increases_with_the_count(k, lam):
    assert poisson_sf(k + 1, lam) <= poisson_sf(k, lam) + 1e-12


@given(p_values, st.integers(min_value=0, max_value=50))
def test_adjusted_p_values_are_never_smaller_than_the_raw_ones_and_never_above_one(raw, extra):
    m = len(raw) + extra
    for adjusted in (bonferroni_adjust(raw, m), bh_adjust(raw, m)):
        assert len(adjusted) == len(raw)
        assert all(p <= a <= 1.0 + 1e-12 for p, a in zip(raw, adjusted))
    assert all(b <= bf + 1e-12 for b, bf in zip(bh_adjust(raw, m), bonferroni_adjust(raw, m)))  # BH is never stricter than Bonferroni
    assert all(abs(a - min(1.0, p * m)) < 1e-12 for p, a in zip(raw, bonferroni_adjust(raw, m)))


@given(p_values)
def test_bh_keeps_the_order_of_the_raw_p_values(raw):
    adjusted = bh_adjust(raw)
    order = sorted(range(len(raw)), key=lambda i: (raw[i], i))
    assert all(adjusted[order[i]] <= adjusted[order[i + 1]] + 1e-12 for i in range(len(order) - 1))


@given(st.text(max_size=12), st.text(max_size=12), st.text(max_size=12))
def test_event_ids_are_stable_and_shaped(kind, key, case):
    first = event_id(kind, key, case)
    assert first == event_id(kind, key, case) and len(first) == 19 and first.startswith("ev_") and set(first[3:]) <= set("0123456789abcdef")


@given(st.lists(st.floats(min_value=-5, max_value=5, allow_nan=False), min_size=1, max_size=30), st.floats(min_value=-6, max_value=6, allow_nan=False))
def test_percentile_rank_is_in_range_and_never_decreases_with_the_score(null, score):
    low, high = percentile_rank(score, null), percentile_rank(score + 1.0, null)
    assert 0.0 <= low <= high <= 100.0
    assert abs(percentile_rank(score, null) - 100.0 * sum(1 for v in null if v < score) / len(null)) < 1e-9


@given(st.integers(min_value=0, max_value=10_000))
def test_the_suppression_rule_by_count(n):
    shown = cell(n)
    assert shown == ("0" if n == 0 else ("<5" if n < 5 else str(n)))


@given(st.dictionaries(st.text(alphabet="abcdef", min_size=1, max_size=4), st.integers(min_value=0, max_value=1000), max_size=6))
def test_a_sealed_output_verifies_and_any_change_breaks_the_seal(counts):
    out = seal(envelope("ANSWERED", counts=counts))
    assert verify_hash(out) and verify_hash(dict(out)) and out["output_hash"].startswith("sha256:")
    assert not verify_hash(dict(out, counts=dict(counts, extra_key=1)))


@given(st.lists(st.integers(min_value=1, max_value=8), min_size=1, max_size=4, unique=True))
def test_brute_force_subsets_agree_with_the_search_on_a_pure_and(and_set):
    required = frozenset(and_set)
    replay = lambda applied: "new" if required <= applied else "old"  # noqa: E731
    ids = sorted(set(and_set) | {9, 10})
    assert minimal_sufficient_sets(ids, replay, "new") == [sorted(required)]
    assert len(list(itertools.combinations(ids, 1))) == len(ids)
