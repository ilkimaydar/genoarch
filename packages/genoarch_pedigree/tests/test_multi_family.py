"""S16-17, the combination half (IMP88): the Bayes factors of independent families multiply, the points add on the S04 scale and stop at the ruleset's cap.

Every record is SYNTHETIC (invented figures, or the spec's SYN-F1 family under a second label; no real person). The independence of the families is
assumed and stated in the output, never checked. Compound-heterozygous pair scoring is not built and is not tested here."""
from __future__ import annotations

import copy
import math
import re

import pytest
from genoarch_pedigree import NOTICE, S16InputError, run
from genoarch_pedigree.multi_family import BASES, BASIS, MIN_FAMILIES, combine_families

from ._helpers import syn_request

FORBIDDEN = re.compile(r"diagnos|patho" + "genic|patient[- ]ready|clinical[- ]grade|reportable|actionable|treat(?:ment)? recommend", re.IGNORECASE)


def fake(family_id, bf, grid=None, ruleset="clingen-2024", cap=5.0):
    """A scored family reduced to the fields the combination reads."""
    seg = {"status": "OK", "bayes_factor": bf, "ruleset": ruleset, "points_cap": cap, "sensitivity": {"bf_min": grid[0], "bf_max": grid[1]} if grid else None}
    return {"family_id": family_id, "segregation": seg}


def test_the_combined_factor_is_the_product_and_the_points_follow_the_s04_scale() -> None:
    # three independent families of factor 2 each: 2 * 2 * 2 = 8; 8 ln(8) / ln(350) = 2.84, truncated to 2.8 (the Jarvik and Browning identity BF = 2^m)
    out = combine_families([fake("SYN-A", 2.0), fake("SYN-B", 2.0), fake("SYN-C", 2.0)])
    assert out["status"] == "OK" and out["n_families"] == 3 and out["direction"] == "PP1"
    assert out["log10_bf_nominal"] == pytest.approx(3 * math.log10(2.0)) and out["log10_bf_reported"] == pytest.approx(out["log10_bf_nominal"])
    assert out["points"] == 2.8 and out["criterion"] == "PP1" and out["strength_tavtigian"] == "Moderate"
    assert out["families_without_grid"] == [0, 1, 2] and out["family_ids"] == ["SYN-A", "SYN-B", "SYN-C"]


def test_two_real_runs_combine_and_the_cap_of_the_ruleset_holds() -> None:
    first = run(syn_request())
    second = copy.deepcopy(first)
    second["family_id"] = "SYN-F2"  # the spec's family again, under a second label
    single = first["segregation"]
    out = combine_families([first, second])
    assert single["points"] == 3.2 and out["status"] == "OK" and out["ruleset"] == single["ruleset"] and out["points_cap"] == single["points_cap"]
    assert out["log10_bf_nominal"] == pytest.approx(2 * single["log10_bf"])
    assert out["log10_bf_reported"] == pytest.approx(2 * math.log10(single["sensitivity"]["bf_min"]))
    assert out["points"] == out["points_cap"] == 5.0 and out["families_without_grid"] == []


def test_the_basis_is_the_single_family_rule_and_another_value_changes_the_output() -> None:
    assert BASIS == "grid_worst_case" and set(BASES) == {"grid_worst_case", "nominal"}
    pair = [fake("SYN-A", 4.0, grid=(2.0, 8.0)), fake("SYN-B", 4.0, grid=(2.0, 8.0))]
    worst = combine_families(pair)  # 2 * 2 = 4: 8 ln(4) / ln(350) = 1.89, truncated to 1.8
    nominal = combine_families(pair, basis="nominal")  # 4 * 4 = 16: 8 ln(16) / ln(350) = 3.79, truncated to 3.7
    assert worst["basis"] == "grid_worst_case" and worst["points"] == 1.8 and nominal["basis"] == "nominal" and nominal["points"] == 3.7
    assert worst["log10_bf_nominal"] == nominal["log10_bf_nominal"] and worst["log10_bf_reported"] < nominal["log10_bf_reported"]


def test_the_evidence_against_a_variant_uses_the_other_end_of_the_grid() -> None:
    pair = [fake("SYN-A", 0.1, grid=(0.05, 0.3)), fake("SYN-B", 0.1, grid=(0.05, 0.3))]
    out = combine_families(pair)  # 0.3 * 0.3 = 0.09: 8 ln(0.09) / ln(350) = -3.29, truncated toward zero to -3.2
    assert out["direction"] == "BS4" and out["points"] == -3.2 and out["criterion"] == "BS4" and out["log10_bf_reported"] == pytest.approx(2 * math.log10(0.3))


def test_a_worst_case_that_reverses_the_direction_withholds_the_points() -> None:
    pair = [fake("SYN-A", 3.0, grid=(0.5, 6.0)), fake("SYN-B", 3.0, grid=(0.5, 6.0))]  # 9 at the nominal setting, 0.25 at the worst one
    out = combine_families(pair)
    assert out["status"] == "WITHHELD" and out["points"] is None and out["criterion"] is None and "reverses" in out["withheld_reason"]
    assert out["direction"] == "PP1" and out["log10_bf_nominal"] == pytest.approx(math.log10(9.0))
    assert combine_families(pair, basis="nominal")["status"] == "OK"


def test_evidence_between_one_point_for_and_against_stays_unlabelled() -> None:
    out = combine_families([fake("SYN-A", 1.2), fake("SYN-B", 1.1)])  # 1.32: 8 ln(1.32) / ln(350) = 0.38, truncated to 0.3
    assert out["direction"] == "none" and out["points"] == 0.3 and out["criterion"] == "none" and out["strength_tavtigian"] == "None"


def test_a_factor_of_zero_scores_the_negative_cap_and_has_no_logarithm() -> None:
    out = combine_families([fake("SYN-A", 0.0), fake("SYN-B", 5.0)])
    assert out["status"] == "OK" and out["direction"] == "BS4" and out["points"] == -4.0
    assert out["log10_bf_nominal"] is None and out["log10_bf_reported"] is None


def test_a_long_list_cannot_overflow_and_the_order_does_not_matter() -> None:
    many = [fake(f"SYN-{i}", 1e30) for i in range(40)]  # 10^1200 as a product
    out = combine_families(many)
    assert out["points"] == 5.0 and out["log10_bf_nominal"] == pytest.approx(1200.0)
    shuffled = [fake("SYN-A", 3.0), fake("SYN-B", 1.5), fake("SYN-C", 2.5)]
    one, other = combine_families(shuffled), combine_families(list(reversed(shuffled)))
    assert one["log10_bf_nominal"] == pytest.approx(other["log10_bf_nominal"]) and one["points"] == other["points"]


def test_the_output_states_its_limits_and_carries_the_notice() -> None:
    out = combine_families([fake("SYN-A", 2.0), fake("SYN-B", 2.0)])
    assert out["independence"] == "assumed, not checked" and out["strength_jarvik2016_multi_family"] is None
    assert out["human_confirmation_required"] is True and out["research_triage"] is True and out["notice"] == NOTICE
    withheld = combine_families([fake("SYN-A", 3.0, grid=(0.5, 6.0)), fake("SYN-B", 3.0, grid=(0.5, 6.0))])
    assert not FORBIDDEN.search(repr(out)) and not FORBIDDEN.search(repr(withheld))


BAD = {
    "one family only": ([fake("SYN-A", 2.0)], "E_COMBINE_COUNT"),
    "no family": ([], "E_COMBINE_COUNT"),
    "a string in place of a list": ("SYN-A SYN-B", "E_COMBINE_COUNT"),
    "an output that is not a mapping": ([fake("SYN-A", 2.0), "SYN-B"], "E_COMBINE_NOT_SCORED"),
    "a family with no segregation block": ([fake("SYN-A", 2.0), {"family_id": "SYN-B", "segregation": None}], "E_COMBINE_NOT_SCORED"),
    "a family whose status is not OK": ([fake("SYN-A", 2.0), {"family_id": "SYN-B", "segregation": {"status": "ABSTAINED"}}], "E_COMBINE_NOT_SCORED"),
    "the same family id twice": ([fake("SYN-DUP", 2.0), fake("SYN-DUP", 3.0)], "E_COMBINE_FAMILY"),
    "a family without an id": ([fake("SYN-A", 2.0), fake("", 3.0)], "E_COMBINE_FAMILY"),
    "two rulesets": ([fake("SYN-A", 2.0), fake("SYN-B", 2.0, ruleset="jarvik-2016", cap=4.0)], "E_COMBINE_RULESET"),
    "a cap that is not a number": ([fake("SYN-A", 2.0, cap="5"), fake("SYN-B", 2.0, cap="5")], "E_COMBINE_RULESET"),
    "a negative factor": ([fake("SYN-A", 2.0), fake("SYN-B", -1.0)], "E_COMBINE_FIGURE"),
    "a factor that is not a number": ([fake("SYN-A", 2.0), fake("SYN-B", "3")], "E_COMBINE_FIGURE"),
    "a boolean factor": ([fake("SYN-A", 2.0), fake("SYN-B", True)], "E_COMBINE_FIGURE"),
    "an infinite factor": ([fake("SYN-A", 2.0), fake("SYN-B", math.inf)], "E_COMBINE_FIGURE"),
    "a factor that is not a number value": ([fake("SYN-A", 2.0), fake("SYN-B", math.nan)], "E_COMBINE_FIGURE"),
    "a grid end that is not a number": ([fake("SYN-A", 2.0, grid=(1.0, None)), fake("SYN-B", 2.0)], "E_COMBINE_FIGURE"),
}


@pytest.mark.parametrize("label", sorted(BAD))
def test_a_set_that_is_not_a_set_of_scored_families_is_refused_with_a_code(label) -> None:
    outputs, code = BAD[label]
    with pytest.raises(S16InputError) as error:
        combine_families(outputs)
    assert error.value.code == code and "SYN-DUP" not in str(error.value)


def test_an_unknown_basis_and_the_family_floor_are_refused_and_named_by_constants() -> None:
    with pytest.raises(S16InputError) as error:
        combine_families([fake("SYN-A", 2.0), fake("SYN-B", 2.0)], basis="best_case")
    assert error.value.code == "E_COMBINE_BASIS" and "best_case" not in str(error.value) and MIN_FAMILIES == 2
