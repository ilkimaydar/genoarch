"""Interval arithmetic, exact reciprocal overlap and the sorted index."""

import random

import pytest
from genoarch_svcnv.intervals import IntervalIndex, hull, length, minimum_fraction, overlap_len, reciprocal_ok, reciprocal_overlap


def test_length_and_overlap():
    assert length(5, 9) == 5 and length(9, 5) == 0
    assert overlap_len(1, 10, 10, 20) == 1 and overlap_len(1, 9, 10, 20) == 0 and overlap_len(1, 100, 20, 30) == 11


def test_reciprocal_threshold_is_exact_at_four_fifths():
    # 80 shared bases of 100 and of 100: exactly 0.8 passes, one base fewer fails
    assert reciprocal_ok(1, 100, 21, 120, 0.8)
    assert not reciprocal_ok(1, 100, 22, 121, 0.8)
    assert reciprocal_overlap(1, 100, 21, 120) == pytest.approx(0.8)


def test_reciprocal_needs_both_sides():
    # a small interval inside a large one overlaps fully on its own side but not on the other
    assert not reciprocal_ok(1, 100, 1, 1000, 0.8)
    assert reciprocal_ok(1, 100, 1, 1000, 0.1)


def test_reciprocal_empty_and_disjoint():
    assert not reciprocal_ok(1, 10, 20, 30, 0.1) and not reciprocal_ok(10, 1, 1, 10, 0.1)
    assert reciprocal_overlap(1, 10, 20, 30) == 0.0


@pytest.mark.parametrize("bad", [-0.1, 1.5, True, "0.8", None])
def test_minimum_must_be_a_fraction(bad):
    with pytest.raises(ValueError):
        minimum_fraction(bad)


def test_index_matches_brute_force():
    rng = random.Random(7)
    triples = []
    for i in range(200):
        s = rng.randrange(1, 5000)
        triples.append((s, s + rng.randrange(0, 300), i))
    index = IntervalIndex(triples)
    assert len(index) == 200
    for _ in range(300):
        qs = rng.randrange(1, 5300)
        qe = qs + rng.randrange(0, 400)
        expected = sorted(i for s, e, i in triples if s <= qe and e >= qs)
        assert sorted(index.query(qs, qe)) == expected
    assert index.query(10, 5) == []


def test_index_order_is_deterministic():
    index = IntervalIndex([(5, 9, "b"), (1, 20, "a"), (5, 9, "c")])
    assert index.query(1, 100) == ["a", "b", "c"]


def test_hull():
    assert hull([(5, 9), (1, 3), (7, 20)]) == (1, 20) and hull([]) is None
