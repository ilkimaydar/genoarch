"""Every DEFAULT_ASSUMED choice sits in one settings object, carries its decision id, and another value changes the output."""

from __future__ import annotations

import pytest
from genoarch_target_sub_ext.settings import CHOICE_LABEL, DECISIONS, DEFAULT_LABEL, DEFAULT_SETTINGS, assumptions, decision_value, is_default, wording_state

from ._helpers import changed_paths, report, walk_strings

# decisions whose value changes no result of the worked example, only the label and the recorded choice (see the report: the tasks that
# would consume SB9-D1 and SB9-D3 are IMP39 tasks; S09-contract is tested on the schemas in test_contract.py)
LABEL_ONLY_HERE = {"S09-contract", "SB9-D1", "SB9-D3"}
FLIPS = [(did, field, alt) for did, (field, _default, alts, _meaning) in DECISIONS.items() for alt in alts]


def test_thirteen_decisions_each_with_a_field_a_default_and_an_alternative():
    assert len(DECISIONS) == 13
    for did, (field, default, alts, meaning) in DECISIONS.items():
        assert getattr(DEFAULT_SETTINGS, field) == default, did
        assert alts and default not in alts, did
        assert meaning and is_default(DEFAULT_SETTINGS, did) and decision_value(DEFAULT_SETTINGS, did) == default


def test_with_values_refuses_an_unknown_name_and_an_unknown_value():
    with pytest.raises((ValueError, TypeError, KeyError)):
        DEFAULT_SETTINGS.with_values(od_999="a")
    with pytest.raises((ValueError, TypeError, KeyError)):
        DEFAULT_SETTINGS.with_values(od_014="zzz")


def test_a_default_is_labelled_default_assumed_and_another_value_caller_choice():
    for did, field, alt in FLIPS:
        flipped = DEFAULT_SETTINGS.with_values(**{field: alt})
        (default_item,) = assumptions(DEFAULT_SETTINGS, did)
        (other_item,) = assumptions(flipped, did)
        assert default_item["label"] == DEFAULT_LABEL and other_item["label"] == CHOICE_LABEL, did
        assert default_item["decision"] == other_item["decision"] == did and default_item["choice"] != other_item["choice"], did


def test_every_assumption_in_the_default_report_is_labelled_default_assumed_and_all_thirteen_are_listed():
    rep = report()
    found: list[dict] = []

    def visit(node):
        if isinstance(node, dict):
            for key, value in node.items():
                if key == "assumptions":
                    found.extend(value)
                visit(value)
        elif isinstance(node, list):
            for item in node:
                visit(item)

    visit(rep)
    assert found and {item["decision"] for item in found} <= set(DECISIONS)
    assert {item["decision"] for item in rep["decisions_used"]} == set(DECISIONS)
    assert all(item["label"] == DEFAULT_LABEL for item in rep["decisions_used"])
    # the one block that is not at the default is the demonstration of a release under OD-014 (b), and it says so
    other = [item for item in found if item["label"] != DEFAULT_LABEL]
    assert [(i["decision"], i["choice"], i["label"]) for i in other] == [("OD-014", "b", CHOICE_LABEL)]
    assert rep["variant_mode"]["drill_release_gate"]["assumptions"] == other
    assert sum(1 for text in walk_strings(rep) if text == CHOICE_LABEL) == 1


@pytest.mark.parametrize("did,field,alt", FLIPS, ids=[f"{d}-{a}" for d, _f, a in FLIPS])
def test_another_value_changes_the_label_and_the_choice_and_where_a_result_depends_on_it_that_result(did, field, alt):
    base, other = report(), report(DEFAULT_SETTINGS.with_values(**{field: alt}))
    (item,) = [i for i in other["decisions_used"] if i["decision"] == did]
    assert item["label"] == CHOICE_LABEL and item["choice"] == alt
    moved = [p for p in changed_paths(base, other) if "assumptions" not in p and not p.startswith("/decisions_used")]
    if did in LABEL_ONLY_HERE:
        assert moved == [], (did, moved)
    else:
        assert moved, f"{did}: no result of the worked example depends on it"


def test_the_wording_state_follows_the_two_review_decisions():
    assert wording_state(DEFAULT_SETTINGS, "OD-013") == "unreviewed" == wording_state(DEFAULT_SETTINGS, "OD-055")
    assert wording_state(DEFAULT_SETTINGS.with_values(od_013_review_recorded=True), "OD-013") == "review_recorded"
