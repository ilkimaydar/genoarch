"""The evaluation harness skeleton (section 8): metric functions on invented numbers only. Nothing here measures mechanism accuracy."""

from __future__ import annotations

import pytest
from genoarch_mechanism import evaluate as V


def test_auroc_known_values():
    assert V.auroc([3, 4, 5], [0, 1, 2]) == 1.0
    assert V.auroc([0, 1, 2], [3, 4, 5]) == 0.0
    assert V.auroc([1, 1], [1, 1]) == 0.5
    assert V.auroc([2, 0], [1]) == 0.5
    with pytest.raises(ValueError):
        V.auroc([], [1.0])


def test_bootstrap_interval_is_repeatable_and_ordered():
    pos = [1.0 + i * 0.1 for i in range(30)]
    neg = [0.5 + i * 0.1 for i in range(30)]
    a = V.bootstrap_auroc_interval(pos, neg, "s", draws=200)
    assert a == V.bootstrap_auroc_interval(pos, neg, "s", draws=200) and a[0] <= a[1]
    assert V.bootstrap_auroc_interval(pos, neg, "t", draws=200) != a


def test_e1_threshold():
    strong = V.e1_passes([2.0 + i * 0.1 for i in range(40)], [i * 0.1 for i in range(40)])
    weak = V.e1_passes([i * 0.1 for i in range(40)], [i * 0.1 + 0.02 for i in range(40)])
    assert strong.id == "E1" and strong.passed and not weak.passed


def test_e2_ece():
    perfect = V.e2_passes([0.1] * 90 + [0.9] * 10, [1 if i % 10 == 0 else 0 for i in range(90)] + [0] + [1] * 9)  # every equal-count bin is calibrated
    assert V.expected_calibration_error([0.5, 0.5], [0, 1], bins=1) == 0.0
    assert V.expected_calibration_error([0.9, 0.9], [0, 0], bins=1) == pytest.approx(0.9)
    assert not V.e2_passes([0.9] * 20, [0] * 20).passed
    assert perfect.passed
    with pytest.raises(ValueError):
        V.expected_calibration_error([0.5], [])


def test_e3_false_implausible_rate():
    assert V.e3_passes(["plausible"] * 95 + ["implausible"] * 5).passed  # 0.05 <= 0.065
    assert not V.e3_passes(["plausible"] * 90 + ["implausible"] * 10).passed
    with pytest.raises(ValueError):
        V.e3_passes([])


def test_e4_margin():
    assert V.e4_passes(0.80, 0.81).passed and V.e4_passes(0.79, 0.81).passed
    assert not V.e4_passes(0.70, 0.81).passed


def test_e5_detects_a_difference():
    counter = iter(range(10))
    assert not V.e5_passes(lambda: (str(next(counter)), [])).passed
    assert V.e5_passes(lambda: ("same", ["a"])).passed


def test_e6_needs_every_case():
    assert V.e6_passes(lambda i: ["TISSUE_NOT_COVERED"], cases=5).passed
    assert not V.e6_passes(lambda i: ["TISSUE_NOT_COVERED"] if i else [], cases=5).passed
    assert not V.e6_passes(lambda i: ["TISSUE_NOT_COVERED", "INCONCLUSIVE"], cases=3).passed


def test_e7_flags_a_gated_module_and_a_missing_block():
    assert V.e7_passes(["string-db.org"], ["string"], ["spliceai", "alphagenome"]).passed
    assert not V.e7_passes([], ["spliceai"], ["spliceai", "alphagenome"]).passed
    assert not V.e7_passes([], [], ["spliceai"]).passed


def test_thresholds_are_the_section_8_picks():
    assert (V.E1_AUROC_LOWER, V.E2_ECE_MAX, V.E3_FALSE_IMPLAUSIBLE_MAX, V.E4_AUROC_MARGIN) == (0.55, 0.05, 0.065, 0.02)
