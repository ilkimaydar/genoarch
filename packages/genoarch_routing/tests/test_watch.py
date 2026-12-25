"""Dated pins, the dirty set, the look budget and the alert policy (S08 sections 4.3, 4.6, 5, 6 and 7; backlog tasks 7, 8 and 10, offline parts)."""

from __future__ import annotations

import dataclasses
from datetime import date

import pytest
from genoarch_routing import (
    LookBudget,
    RoutingError,
    alert_decision,
    asof_output,
    diff_pins,
    dirty_stages,
    match_watch,
    per_look_alpha,
    pins_as_of,
    transition_of,
    verify_hash,
)
from genoarch_routing.watch import independent_looks_false_alert, is_dirty, pin_record


def pin(pin_id, resource, published_at, quality="release", label=None):
    return {"pin_id": pin_id, "resource": resource, "version_label": label or ("v" + str(pin_id)), "published_at": published_at, "date_quality": quality}


PINS = [
    pin(41, "hpo", "2026-06-01"),
    pin(44, "hpo", "2026-09-03"),
    pin(52, "clinvar", "2026-10-01"),
    pin(57, "clinvar", "2026-11-05"),
    pin(60, "gencc", "2026-09-14", "observed"),
]


# ---- as-of mode (S08 section 6)
def test_as_of_takes_the_newest_pin_on_or_before_the_day():
    chosen, undatable = pins_as_of(PINS, ["hpo", "clinvar", "gencc"], date(2026, 10, 2))
    assert [(p["resource"], p["pin_id"]) for p in chosen] == [("clinvar", 52), ("gencc", 60), ("hpo", 44)]  # sorted by resource name
    assert undatable == []
    assert {p["resource"]: p["pin_id"] for p in pins_as_of(PINS, ["hpo", "clinvar"], date(2026, 11, 5))[0]} == {
        "hpo": 44,
        "clinvar": 57,
    }  # the release day counts
    assert {p["resource"]: p["pin_id"] for p in pins_as_of(PINS, ["hpo", "clinvar"], date(2026, 11, 4))[0]} == {"hpo": 44, "clinvar": 52}
    assert {p["resource"]: p["pin_id"] for p in pins_as_of(PINS, ["hpo"], date(2026, 9, 2))[0]} == {
        "hpo": 41
    }  # HPO v2026-09-01 shows 03 Sep: the later date is used


def test_a_resource_with_no_pin_on_or_before_the_day_is_named_undatable_not_guessed():
    chosen, undatable = pins_as_of(PINS, ["hpo", "clinvar"], date(2026, 5, 1))
    assert chosen == [] and undatable == ["clinvar", "hpo"]
    assert pins_as_of(PINS, ["omim"], date(2026, 12, 1)) == ([], ["omim"])  # a class D resource has no pin at all
    assert pins_as_of([pin(1, "x", None)], ["x"], date(2026, 12, 1)) == ([], ["x"])  # no release date: refused
    assert pins_as_of([pin(1, "x", "")], ["x"], date(2026, 12, 1)) == ([], ["x"])


def test_an_observed_pin_is_invisible_before_its_observation_date():
    assert pins_as_of(PINS, ["gencc"], date(2026, 9, 13)) == ([], ["gencc"])
    assert pins_as_of(PINS, ["gencc"], date(2026, 9, 14))[0][0]["pin_id"] == 60


def test_the_same_date_is_broken_by_the_larger_pin_id_and_the_result_is_sorted_by_resource():
    tied = [pin(7, "r", "2026-01-01"), pin(9, "r", "2026-01-01"), pin(1, "a", "2026-01-01")]
    chosen, _ = pins_as_of(tied, ["r", "a", "r"], date(2026, 1, 1))
    assert [(p["resource"], p["pin_id"]) for p in chosen] == [("a", 1), ("r", 9)]


def test_the_as_of_output_is_sealed_and_a_dated_pin_set_is_answered():
    out = asof_output(PINS, ["hpo", "clinvar"], date(2026, 10, 2))
    assert out["status"] == "ANSWERED" and out["knowledge_asof"] == "2026-10-02" and [p["pin_id"] for p in out["pins"]] == [52, 44]
    assert verify_hash(out) and out["abstention"] is None


def test_an_undatable_resource_denies_the_as_of_output_with_the_resource_count():
    out = asof_output(PINS, ["hpo", "omim", "other"], date(2026, 10, 2))
    assert out["status"] == "DENIED" and out["abstention"]["reason"] == "undatable_resource" and out["pins"] == []
    assert out["abstention"]["statistic"] == {"undatable": 2.0} and out["knowledge_asof"] == "2026-10-02" and verify_hash(out)


# ---- detection by comparison (S08 section 7)
def test_diff_pins_lists_changed_added_and_removed_resources_and_is_idempotent():
    stored = [pin(41, "hpo", "2026-06-01"), pin(52, "clinvar", "2026-10-01"), pin(70, "old_source", "2026-01-01")]
    current = [pin(44, "hpo", "2026-09-03"), pin(52, "clinvar", "2026-10-01"), pin(60, "gencc", "2026-09-14", "observed")]
    first = diff_pins(stored, current)
    assert first["changed"] == [{"resource": "hpo", "from_pin": 41, "to_pin": 44, "published_at": "2026-09-03"}]
    assert [p["resource"] for p in first["added"]] == ["gencc"] and [p["resource"] for p in first["removed"]] == ["old_source"]
    assert diff_pins(stored, current) == first  # a catch-up after missed ticks gives the same answer
    assert diff_pins(current, current) == {"changed": [], "added": [], "removed": []}


# ---- the dirty set (S08 section 4.3)
def test_a_change_dirties_stages_whose_resources_intersect_it_and_everything_downstream():
    stages = {"S01": ["hpo"], "S04": ["clinvar", "gnomad"], "S05": ["gencc"], "S06": []}
    assert dirty_stages(stages, ["clinvar"]) == ["S04"]
    assert dirty_stages(stages, ["hpo", "gencc"]) == ["S01", "S05"]
    assert dirty_stages(stages, ["unrelated"]) == [] and dirty_stages(stages, []) == []
    upstream = {"S05": ["S04"], "S06": ["S05"], "S07": ["S02"]}
    assert dirty_stages(stages, ["clinvar"], upstream) == ["S04", "S05", "S06"]  # the dirt travels down the chain
    assert dirty_stages(stages, ["clinvar"], {"S09": ["S04"]}) == ["S04", "S09"]  # a stage that only appears upstream is included


def test_the_dirty_walk_stops_on_a_cycle():
    assert dirty_stages({"A": ["x"], "B": [], "C": []}, ["x"], {"B": ["A", "C"], "C": ["B"]}) == ["A", "B", "C"]


# ---- local-mode matching: the case never leaves the user's side
def test_match_watch_returns_only_what_the_watch_list_names():
    watch = {"genes": ["SYNTHG1", "SYNTHG2"], "variants": ["7:g.1000200G>A"], "hpo_terms": ["HP:0001250"]}
    feed = {
        "genes": ["SYNTHG1", "OTHER"],
        "variants": ["7:g.1000200G>A", "1:g.5A>T"],
        "hpo_terms": ["HP:0000252"],
        "gene_disease_pairs": [["SYNTHG2", "MONDO:0000001"], ["OTHER", "MONDO:0000002"]],
    }
    matched = match_watch(watch, feed)
    assert matched == {"genes": ["SYNTHG1"], "variants": ["7:g.1000200G>A"], "hpo_terms": [], "gene_disease_pairs": [["SYNTHG2", "MONDO:0000001"]]}
    assert is_dirty(matched) and not is_dirty(match_watch(watch, {})) and not is_dirty(match_watch({}, feed))


# ---- the look budget (S08 sections 4.6 and 5)
def test_the_per_look_level_is_the_bonferroni_split_of_the_case_budget():
    assert per_look_alpha(0.05, 36) == 0.05 / 36 and abs(per_look_alpha(0.05, 36) - 0.001388889) < 1e-9
    assert per_look_alpha(0.05, 1) == 0.05
    for bad in ((0.0, 36), (1.0, 36), (-0.1, 36), (0.05, 0)):
        with pytest.raises(RoutingError):
            per_look_alpha(*bad)


def test_the_independent_looks_reference_values():
    assert abs(independent_looks_false_alert(0.02, 36) - 0.5168) < 1e-4  # the 0.517 of S08 section 5
    assert abs(independent_looks_false_alert(0.05 / 36, 36) - 0.0488) < 1e-4 and independent_looks_false_alert(0.05 / 36, 36) < 0.05
    assert independent_looks_false_alert(0.0, 36) == 0.0 and independent_looks_false_alert(0.3, 0) == 0.0


def test_the_look_budget_is_immutable_and_runs_out():
    budget = LookBudget(0.05, 3)
    assert budget.remaining == 3 and budget.level == 0.05 / 3
    spent = budget.spend().spend().spend()
    assert (budget.used, spent.used, spent.remaining) == (0, 3, 0)
    with pytest.raises(RoutingError):
        spent.spend()
    with pytest.raises(dataclasses.FrozenInstanceError):
        budget.used = 2  # type: ignore[misc]
    assert LookBudget(0.05, 3, used=9).remaining == 0


# ---- the alert event and the alert policy
@pytest.mark.parametrize(
    "prev, new, expected, refuted",
    [
        (("ABSTAINED", None), ("ANSWERED", "g1"), "abstain_to_answer", False),
        (("ANSWERED", "g1"), ("ANSWERED", "g2"), "answer_changed", False),
        (("ANSWERED", "g1"), ("ABSTAINED", None), "downgrade", False),
        (("ANSWERED", "g1"), ("ANSWERED", "g1"), None, False),
        (("ABSTAINED", None), ("ABSTAINED", None), None, False),
        (("ANSWERED", "g1"), ("ANSWERED", "g1"), "refuted", True),
    ],
)
def test_transition_of(prev, new, expected, refuted):
    assert transition_of(prev[0], prev[1], new[0], new[1], refuted=refuted) == expected


def test_an_alert_fires_only_on_a_transition_that_passes_the_rule_and_downgrades_weigh_the_same():
    budget = LookBudget(0.05, 36)
    for event in ("abstain_to_answer", "answer_changed", "downgrade", "refuted"):
        assert alert_decision(event, rule_passed=True, integrity="reproduced", budget=budget) == {
            "fire": True,
            "event": event,
            "withheld_reason": None,
            "banner": None,
            "per_look_alpha": budget.level,
        }
    quiet = alert_decision("abstain_to_answer", rule_passed=False, integrity="reproduced", budget=budget)
    assert quiet["fire"] is False and quiet["event"] is None and quiet["banner"] is None
    assert alert_decision(None, rule_passed=True, integrity="not_run", budget=budget)["fire"] is False


def test_a_withheld_alert_says_watch_paused_and_the_reasons_come_in_a_fixed_order():
    budget, spent = LookBudget(0.05, 2), LookBudget(0.05, 2, used=2)
    mismatch = alert_decision("answer_changed", rule_passed=True, integrity="mismatch", budget=spent, undatable=["omim"])
    assert mismatch["withheld_reason"] == "integrity_mismatch" and mismatch["banner"] == "watch paused" and mismatch["fire"] is False
    assert (
        alert_decision("answer_changed", rule_passed=True, integrity="reproduced", budget=spent, undatable=["omim"])["withheld_reason"] == "undatable_resource"
    )
    assert alert_decision("answer_changed", rule_passed=True, integrity="reproduced", budget=spent)["withheld_reason"] == "look_budget_spent"
    assert alert_decision("answer_changed", rule_passed=True, integrity="not_run", budget=budget)["fire"] is True  # not run is not a mismatch


def test_pin_record_validates_the_pin_shape():
    assert pin_record(pin(44, "hpo", "2026-09-03")).pin_id == 44
    for bad in (pin(44, "hpo", "2026-09-03", "guessed"), pin(44, "hpo", "yesterday"), {"pin_id": 44}):
        with pytest.raises(ValueError):
            pin_record(bad)
