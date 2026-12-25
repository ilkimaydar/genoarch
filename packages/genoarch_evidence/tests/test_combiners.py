"""The combiners of S04 sections 4.1 to 4.3: routing, the concordance rule (test A6 stand-in), splice thresholds and the caps."""

from __future__ import annotations

import pytest
from genoarch_evidence import combiners


@pytest.mark.parametrize(
    "consequence,route,term",
    [
        ("missense_variant", "missense", "missense_variant"),
        ("stop_gained", "lof", "stop_gained"),
        ("frameshift_variant&splice_region_variant", "lof", "frameshift_variant"),
        ("synonymous_variant", "splice", "synonymous_variant"),
        ("intron_variant", "splice", "intron_variant"),
        ("splice_region_variant&intron_variant", "splice", "splice_region_variant"),
        ("inframe_deletion", "inframe", "inframe_deletion"),
        ("5_prime_UTR_variant", "none", "5_prime_UTR_variant"),
        ("3_prime_UTR_variant", "none", "3_prime_UTR_variant"),
        ("something_new_variant", "none", None),
        ("missense_variant&splice_region_variant", "missense", "missense_variant"),
    ],
)
def test_routing(consequence, route, term):
    assert combiners.route_consequence(consequence) == (route, term)


def test_concordance_truth_table():
    f = combiners.concordant_points
    assert f(2, 2) == 2 and f(4, 2) == 2 and f(2, 4) == 2 and f(3, 1) == 1  # the weaker magnitude
    assert f(-3, -1) == -1 and f(-2, -4) == -2
    assert f(2, -2) == 0 and f(-2, 1) == 0  # opposite directions
    assert f(2, 0) == 0 and f(-1, 0) == 0  # indeterminate second predictor
    assert f(0, 3) == 0 and f(0, -3) == 0  # an indeterminate primary stays indeterminate: the second can only weaken
    assert f(2, None) == 2 and f(-4, None) == -4


def test_a_second_predictor_never_strengthens():
    for primary in range(-4, 5):
        for second in range(-4, 5):
            combined = combiners.concordant_points(primary, second)
            assert abs(combined) <= abs(primary)
            assert combined == 0 or (combined > 0) == (primary > 0)


@pytest.mark.parametrize("delta,expected", [(0.0, -1), (0.1, -1), (0.1001, 0), (0.15, 0), (0.1999, 0), (0.2, 1), (0.9, 1), (1.0, 1)])
def test_splice_thresholds_are_the_published_ones(delta, expected):
    assert combiners.splice_points(delta) == expected


@pytest.mark.parametrize("bad", [-0.01, 1.01, float("nan")])
def test_a_delta_score_outside_zero_one_is_refused(bad):
    with pytest.raises(ValueError):
        combiners.splice_points(bad)


def test_mechanism_cap_only_limits_the_pathogenic_direction():
    assert combiners.mechanism_cap(4, "GoF") == (1, "mechanism") and combiners.mechanism_cap(3, "DN") == (1, "mechanism")
    assert combiners.mechanism_cap(1, "GoF") == (1, None) and combiners.mechanism_cap(-4, "GoF") == (-4, None)
    assert combiners.mechanism_cap(4, "LoF") == (4, None) and combiners.mechanism_cap(4, "unknown") == (4, None)
    assert combiners.mechanism_cap(4, "unknown", "supporting") == (1, "pp3_cap")  # the field that sub-step 4e supplies


def test_pp3_pm1_joint_cap():
    f = combiners.pp3_pm1_cap
    assert f(4, 2) == 2 and f(3, 2) == 2 and f(2, 2) == 2 and f(1, 2) == 1 and f(4, 4) == 0 and f(4, 8) == 0
    assert f(-3, 2) == -3 and f(2, -2) == 2 and f(0, 2) == 0
