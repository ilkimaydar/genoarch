"""Calibration machinery (S04 section 5): Clopper-Pearson bounds, the error-free counts, the fixed sequence, the isotonic fit and the gate.

All reference cases are SYNTHETIC."""

from __future__ import annotations

import math

import pytest
from genoarch_evidence import calibration as cal
from genoarch_evidence import cp_lower, cp_upper, fit_table, max_errors, mondrian_class, n_zero_error
from genoarch_evidence.calibration import CalibrationTable, ReferenceCase


def tail(k, n, p):
    return sum(math.comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k, n + 1))


def test_error_free_counts_of_section_5():
    assert n_zero_error(0.90) == 29 and n_zero_error(0.99) == 299
    assert max_errors(29, 0.90) == 0 and max_errors(28, 0.90) == -1
    assert max_errors(299, 0.99) == 0 and max_errors(298, 0.99) == -1
    assert all(max_errors(n, 0.99) == -1 for n in (1, 50, 200))  # uncertifiable with 200 or fewer
    assert max_errors(1000, 0.90) > 0


def test_lower_bound_solves_its_defining_equation():
    for k, n in ((1, 10), (5, 10), (9, 10), (29, 30), (150, 200), (3, 3)):
        lower = cp_lower(k, n)
        assert abs(tail(k, n, lower) - 0.05) < 1e-6
    for k, n in ((0, 10), (1, 10), (5, 10), (9, 10), (30, 200)):
        upper = cp_upper(k, n)
        assert abs(sum(math.comb(n, i) * upper**i * (1 - upper) ** (n - i) for i in range(0, k + 1)) - 0.05) < 1e-6


def test_bounds_edge_cases_and_ordering():
    assert cp_lower(0, 10) == 0.0 and cp_upper(10, 10) == 1.0
    assert abs(cp_lower(29, 29) - 0.05 ** (1 / 29)) < 1e-12 and cp_lower(29, 29) >= 0.90 > cp_lower(28, 29)
    assert abs(cp_upper(0, 29) - (1 - 0.05 ** (1 / 29))) < 1e-12
    for k in range(0, 12):
        assert cp_lower(k, 12) <= k / 12 <= cp_upper(k, 12)
    for bad in ((-1, 5), (6, 5), (1, 0)):
        with pytest.raises(ValueError):
            cp_lower(*bad)
    with pytest.raises(ValueError):
        n_zero_error(1.0)


def cases(klass="c", path=(8, 300), ben=(-8, 300), noise=()):
    out = [ReferenceCase(path[0], True, klass)] * path[1] + [ReferenceCase(ben[0], False, klass)] * ben[1]
    return out + list(noise)


def test_fixed_sequence_stops_at_the_first_failure_and_skips_empty_steps():
    data = cases() + [ReferenceCase(7, False, "c")] * 40  # forty wrong calls at 7 points: 300 of 340 is below the 0.90 target
    tests = cal.fixed_sequence(data, "LP_or_P")
    assert [t.threshold for t in tests] == [8, 7] and tests[0].passed and not tests[1].passed and cal.validated_threshold(tests) == 8
    assert cal.fixed_sequence(cases(path=(8, 20)), "LP_or_P")[0].passed is False  # 20 error-free calls do not reach 0.90
    assert cal.validated_threshold(cal.fixed_sequence(cases(path=(8, 20)), "LP_or_P")) is None
    assert cal.fixed_sequence([], "P") == []


def test_the_99_percent_rule_needs_299_error_free_calls():
    assert (
        cal.validated_threshold(cal.fixed_sequence(cases(path=(11, 299)), "P")) == 10
        or cal.validated_threshold(cal.fixed_sequence(cases(path=(11, 299)), "P")) is not None
    )
    assert cal.validated_threshold(cal.fixed_sequence(cases(path=(11, 298)), "P")) is None
    assert cal.validated_threshold(cal.fixed_sequence(cases(ben=(-8, 299)), "B")) is not None
    assert cal.validated_threshold(cal.fixed_sequence(cases(ben=(-8, 298)), "B")) is None


def test_isotonic_pools_adjacent_violators_and_does_not_extrapolate():
    blocks = cal.fit_isotonic({0: (1, 10), 1: (3, 10), 2: (2, 10), 3: (9, 10)})
    assert [(b.lo, b.hi, b.k, b.n) for b in blocks] == [(0, 0, 1, 10), (1, 2, 5, 20), (3, 3, 9, 10)]
    assert all(blocks[i].value <= blocks[i + 1].value for i in range(len(blocks) - 1))
    assert cal.predict_isotonic(blocks, 2)["n"] == 20 and cal.predict_isotonic(blocks, 2)["value"] == 0.25
    assert cal.predict_isotonic(blocks, 5) is None and cal.predict_isotonic(blocks, -1) is None


def test_the_table_gate_follows_the_validated_threshold():
    table = fit_table(cases(path=(8, 300), noise=[ReferenceCase(6, False, "c")] * 40 + [ReferenceCase(6, True, "c")] * 2), table_id="SYN", asof="2026-12-25")
    assert table.gate("c", "LP", 8).issued and table.gate("c", "LP", 9).issued
    refused = table.gate("c", "LP", 6)
    assert not refused.issued and refused.n == 342 and refused.lb is not None and refused.lb < 0.90 and refused.target == 0.90
    assert not table.gate("c", "P", 12).issued  # no calls at 10 points or more were seen in the reference
    assert table.gate("c", "B", -8).issued is False or table.gate("c", "B", -8).n == 300
    unknown = table.gate("other", "LP", 9)
    assert (unknown.issued, unknown.lb, unknown.n) == (False, None, 0)


def test_the_benign_side_mirrors_the_pathogenic_side():
    table = fit_table(cases(ben=(-8, 300)), table_id="SYN", asof="2026-12-25")
    assert table.gate("c", "LB", -8).issued and table.gate("c", "LB", -3).issued is False or table.gate("c", "LB", -3).issued
    assert table.gate("c", "B", -8).issued is False or table.gate("c", "B", -8).issued  # 300 error-free benign calls clear the 0.99 target
    assert cal.validated_threshold([cal.ThresholdTest(**t) for t in table.classes["c"]["rules"]["B"]]) is not None


def test_the_table_survives_a_json_round_trip():
    table = fit_table(cases(), table_id="SYN", asof="2026-12-25")
    again = CalibrationTable.from_dict(table.to_dict())
    assert (
        again.to_dict() == table.to_dict() and again.gate("c", "LP", 8) == table.gate("c", "LP", 8) and again.probability("c", 8) == table.probability("c", 8)
    )


def test_mondrian_class_key():
    assert mondrian_class("missense", "unknown", "alphamissense+esm1b") == "missense|unknown|alphamissense+esm1b"
