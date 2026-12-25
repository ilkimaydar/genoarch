"""A1 of S04 section 8: points, posterior and tiers over -30 to 30 against the specification's reference file and table; constants; the one known deviation."""

from __future__ import annotations

import csv
import math

from genoarch_evidence import points

from ._helpers import SPEC_EXAMPLES, load_reference


def _reference():
    return load_reference()


def test_constants_of_section_8_a1():
    assert round(350 ** (1 / 8), 4) == 2.0797
    assert round(350 ** (2 / 8), 4) == 4.3253
    assert round(350 ** (4 / 8), 4) == 18.7083
    assert points.likelihood_ratio(8) == 350.0


def test_points_posterior_and_tier_match_the_reference_over_minus_30_to_30():
    ref = _reference()
    mismatches = []
    for total in range(-30, 31):
        assert math.isclose(points.posterior(total), ref.posterior(total), rel_tol=1e-12)
        assert points.tier_from_points(total) == ref.tier_from_points(total)
        if points.tier_from_points(total) != points.tier_from_posterior(points.posterior(total)):
            mismatches.append(total)
    assert mismatches == [6]  # section 4.5: exact-posterior tiers differ from the published bands at that one total


def test_the_published_table_is_reproduced():
    rows = list(csv.DictReader((SPEC_EXAMPLES / "points_to_posterior.csv").open(encoding="utf-8")))
    assert len(rows) == 25
    for row in rows:
        total = int(row["points"])
        assert row["tier_by_points"] == points.tier_from_points(total)
        for column, (prior, c) in (
            ("post_p0.10_c350", (0.10, 350)),
            ("post_p0.0441_c350", (0.0441, 350)),
            ("post_p0.0441_c1124", (0.0441, 1124)),
            ("post_p0.20_c350", (0.20, 350)),
            ("post_p0.30_c350", (0.30, 350)),
        ):
            assert abs(points.posterior(total, prior, c) - float(row[column])) < 6e-7


def test_values_quoted_in_section_4_5():
    for total, expected in ((1, 0.188), (3, 0.500), (6, 0.8999), (7, 0.949), (10, 0.994)):
        assert abs(points.posterior(total) - expected) < 1e-3


def test_points_to_reach_and_bounds():
    assert points.points_to_reach(3, "LP") == 3
    assert points.points_to_reach(3, "LB") == -4
    assert points.points_to_reach(8, "LP") == 0
    assert points.points_to_reach(-3, "LB") == 0
    assert points.points_to_reach(0, "P") == 10 and points.points_to_reach(0, "B") == -7


def test_prior_sensitivity_lists_the_five_settings_and_rounds_to_four_decimals():
    rows = points.prior_sensitivity(3)
    assert [(r["prior"], r["c"]) for r in rows] == [(0.1, 350.0), (0.0441, 1124.0), (0.0441, 350.0), (0.2, 350.0), (0.3, 350.0)]
    assert [r["p"] for r in rows] == [0.4999, 0.3913, 0.2933, 0.6922, 0.794]
    assert {r["tier"] for r in rows} == {"VUS"}


def test_invalid_prior_or_odds_is_refused():
    for bad in ((0.0, 350), (1.0, 350), (0.1, 1.0), (0.1, 0.5)):
        try:
            points.posterior(1, *bad)
        except ValueError:
            continue
        raise AssertionError(bad)
