"""The deterministic resolution list of S04 section 4.6 (v0)."""

from __future__ import annotations

from genoarch_evidence import vus


def options(block, reaches):
    return [o["evidence_code"] for o in block["vus_resolution"] if o["reaches"] == reaches]


def test_the_example_at_plus_three():
    block = vus.resolution(3, set())
    assert block["points_to"] == {"LP": 3, "LB": -4}
    assert options(block, "LP") == ["PS2", "PS3", "PS4", "PM3+PP1"]  # one Strong item, or a Moderate plus a Supporting
    assert options(block, "LB") == ["BS2", "BS3", "BS4"]
    assert all(o["gain_per_cost"] is None and o["p_reach_lp"] is None for o in block["vus_resolution"])  # v1 waits for sourced likelihoods


def test_already_there_means_no_options_in_that_direction():
    block = vus.resolution(7, set())
    assert block["points_to"] == {"LP": 0, "LB": -8} and options(block, "LP") == []
    low = vus.resolution(-2, set())
    assert low["points_to"] == {"LP": 8, "LB": 0} and options(low, "LB") == []


def test_used_test_groups_are_not_suggested_again():
    block = vus.resolution(3, {"PS2/PM6", "PS3/BS3"})
    assert options(block, "LP") == ["PS4", "PM3+PP1"] and options(block, "LB") == ["BS2", "BS4"]


def test_larger_gaps_need_more_items_and_options_are_minimal():
    block = vus.resolution(0, set())
    assert options(block, "LP")[:3] == ["PM3+PS3", "PM3+PS4", "PS2+PM3"] and not any(
        set(a.split("+")) < set(b.split("+")) for a in options(block, "LP") for b in options(block, "LP")
    )
    far = vus.resolution(-5, set())
    assert far["points_to"]["LP"] == 11 and all(len(o["evidence_code"].split("+")) == 3 for o in far["vus_resolution"] if o["reaches"] == "LP")
    assert options(vus.resolution(-20, set()), "LP") == []  # more than three items would be needed
    assert len(options(far, "LP")) <= vus.MAX_OPTIONS


def test_pm1_is_never_suggested():
    assert not any("PM1" in o["evidence_code"] for o in vus.resolution(1, set())["vus_resolution"])
