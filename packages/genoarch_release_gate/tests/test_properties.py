"""Property tests: bounds and invariants over generated cases (hypothesis, fixed derivation)."""

from __future__ import annotations

import math

import pytest
from genoarch_release_gate import CaseRow, IndexRow, digest, ece, mantel_haenszel_difference, overlap_flags
from genoarch_release_gate.overlap import overlap_share, stratum_rates
from genoarch_schema.canonical import sha256_hex
from hypothesis import given
from hypothesis import strategies as st

JSON = st.recursive(
    st.none() | st.booleans() | st.integers(-(10**9), 10**9) | st.floats(allow_nan=False, allow_infinity=False, width=32) | st.text(max_size=8),
    lambda inner: st.lists(inner, max_size=4) | st.dictionaries(st.text(max_size=6), inner, max_size=4),
    max_leaves=12,
)


@given(JSON)
def test_digest_agrees_with_the_schema_function(value):
    assert digest(value) == sha256_hex(value)


@st.composite
def worlds(draw):
    diseases = [f"D{i}" for i in range(draw(st.integers(1, 5)))]
    index = [IndexRow(disease_id=d, source_ids=tuple(f"S{j}" for j in range(draw(st.integers(0, 3))))) for d in diseases]
    n = draw(st.integers(1, 30))
    cases = [
        CaseRow(
            case_id=f"C{i}",
            disease_id=draw(st.sampled_from(diseases)),
            source_id=draw(st.sampled_from([None, "S0", "S1", "S2", "S9"])),
            slice=draw(st.sampled_from(["calibration", "evaluation"])),
            hits={"m": draw(st.booleans())},
            confidence=draw(st.floats(0.0, 1.0)),
        )
        for i in range(n)
    ]
    return cases, index


@given(worlds())
def test_shares_rates_and_the_contrast_stay_in_range(world):
    cases, index = world
    flags = overlap_flags(cases, index)
    for name in ("calibration", "evaluation"):
        share, known, unknown = overlap_share(cases, flags, name)
        assert share is None or 0.0 <= share <= 1.0
        assert known + unknown == sum(1 for c in cases if c.slice == name)
    over, other, n1, n0 = stratum_rates(cases, flags, "m")
    assert all(r is None or 0.0 <= r <= 1.0 for r in (over, other)) and n1 + n0 <= len(cases)
    diff, used = mantel_haenszel_difference(cases, flags, "m")
    assert (diff is None) == (used == 0) and (diff is None or -1.0 - 1e-12 <= diff <= 1.0 + 1e-12)


@given(worlds())
def test_flipping_every_hit_flips_the_sign_of_the_contrast(world):
    cases, index = world
    flags = overlap_flags(cases, index)
    flipped = [
        CaseRow(case_id=c.case_id, disease_id=c.disease_id, source_id=c.source_id, slice=c.slice, hits={"m": not c.hits["m"]}, confidence=c.confidence)
        for c in cases
    ]
    a, _ = mantel_haenszel_difference(cases, flags, "m")
    b, _ = mantel_haenszel_difference(flipped, flags, "m")
    assert (a is None and b is None) or math.isclose(a, -b, abs_tol=1e-9)


def e0_rule_ece(conf, correct, bins):
    """The E0 audit's binning written independently with numpy: bin 0 is [0, 1/bins], the others are open on the left."""
    np = pytest.importorskip("numpy")
    conf, correct = np.asarray(conf, dtype=float), np.asarray(correct, dtype=float)
    edges = np.linspace(0, 1, bins + 1)
    total = 0.0
    for i in range(bins):
        m = (conf > edges[i]) & (conf <= edges[i + 1]) if i else (conf >= 0) & (conf <= edges[1])
        if m.any():
            total += m.sum() / len(conf) * abs(conf[m].mean() - correct[m].mean())
    return float(total)


@given(st.lists(st.tuples(st.floats(0.0, 1.0), st.booleans()), min_size=1, max_size=40), st.sampled_from([1, 2, 5, 10, 15]))
def test_ece_equals_the_independent_numpy_binning(pairs, bins):
    conf, hit = [p[0] for p in pairs], [p[1] for p in pairs]
    mine = ece(conf, hit, bins)
    assert 0.0 <= mine <= 1.0 and math.isclose(mine, e0_rule_ece(conf, hit, bins), abs_tol=1e-9)


@given(st.lists(st.sampled_from([i / 15 for i in range(16)]), min_size=1, max_size=20))
def test_ece_edge_values_fall_in_the_same_bin_as_the_numpy_rule(conf):
    hit = [i % 2 == 0 for i in range(len(conf))]
    assert math.isclose(ece(conf, hit, 15), e0_rule_ece(conf, hit, 15), abs_tol=1e-9)
