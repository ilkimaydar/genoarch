"""F25 (WCAG 2.4.1): a short keyboard path to the results.

Before: every phenotype in the list added four Tab stops (the link to the HPO term, Present, Absent, Remove), there was no link past the list, and the
way from the search box to the first control in the results was 28 Tab presses with five terms and 168 with forty. Now Present and Absent are the two
radios of one group, one Tab stop per term (the arrow keys move between them), and a "Skip to results" link is the next stop after the search box.

The "before" counts are in tests/fixtures/tabstops_before_imp13.json. They were computed by the tab-order model of tests/js/a11y_check.mjs on the page of the
base commit, and the same two numbers were measured with real Tab key presses in Chrome for Testing 159 (see the report of IMP13). The model is rules of
the HTML standard applied to the DOM, not a browser: jsdom has no focus navigation. The "after" counts below are from the same model; the real-browser run
on this tree is in the report too. No screen reader was used (NVDA, JAWS, VoiceOver and TalkBack: not tested).
"""
from __future__ import annotations

import json

import pytest
from a11y_helpers import FIXTURES, SYNTHETIC_TERMS, a11y_session, real_index_or_skip  # noqa: F401

BEFORE = json.loads((FIXTURES / "tabstops_before_imp13.json").read_text())
FIVE = ["HP:0001166", "HP:0001083", "HP:0002616", "HP:0001519", "HP:0000545"]  # the Marfan-like example of the page (SYNTHETIC use: no patient)
# What is left between the search box and the first control in the results, besides the rows: the skip link, the three tools under the list (Clear all,
# Make a link, Load saved results), the three example buttons, the Settings summary, and the first control of the results itself.
FIXED_STOPS_AFTER = 1 + 3 + 3 + 1 + 1


@pytest.fixture(scope="module")
def stops(a11y):
    real_index_or_skip()
    out = a11y("tab_stops", indexPath=str(real_index_or_skip()), lists={"5": FIVE, "40": SYNTHETIC_TERMS})
    assert out["page_errors"] == []
    return out["lists"]


def test_the_before_counts_are_the_ones_measured_on_the_base_commit():
    assert BEFORE["base_commit"] == "df8f0ad"
    assert BEFORE["from_search_to_results"] == {"5": 28, "40": 168}
    assert BEFORE["stops_in_term_list"] == {"5": 20, "40": 160} and BEFORE["stops_per_term"] == 4


@pytest.mark.parametrize("terms", ["5", "40"])
def test_tab_presses_from_the_search_box_to_the_results_before_and_after(stops, terms):
    n = int(terms)
    after = stops[terms]["from_search_to_results"]
    before = BEFORE["from_search_to_results"][terms]
    assert stops[terms]["term_rows"] == n
    assert after == 3 * n + FIXED_STOPS_AFTER  # three stops per term: HPO link, the radio group, Remove
    assert after < before
    assert before - after == {"5": 4, "40": 39}[terms]  # one stop per term fewer, and the skip link adds one


@pytest.mark.parametrize("terms", ["5", "40"])
def test_present_and_absent_are_one_radio_group_tab_stop_per_term(stops, terms):
    n = int(terms)
    s = stops[terms]
    assert s["radio_groups"] == n and s["stops_in_term_list"] == 3 * n
    assert s["positive_tabindex"] == []  # no tabindex above 0 anywhere: the order is the document order
    first_row = s["list_stops"][:3]
    assert first_row[0].startswith("a.t-id") and first_row[1].startswith("input") and first_row[2].startswith("button.remove")


@pytest.mark.parametrize("terms", ["5", "40"])
def test_the_skip_link_is_the_next_stop_after_the_search_box_whatever_the_list_length(stops, terms):
    s = stops[terms]
    assert s["skip_link_presses_from_search"] == 1
    assert s["stop_after_search"].startswith("a#skip-results") and "Skip to results" in s["stop_after_search"]


def test_the_skip_link_moves_focus_to_the_results_and_leaves_the_address_alone(a11y):
    out = a11y("skip_results")
    assert out["page_errors"] == []
    link = out["link"]
    assert link["text"] == "Skip to results" and link["href"] == "#results-title"
    assert link["inside_search"] and link["after_input"] and link["before_term_list"] and link["before_results"]
    assert out["results_visible"]
    assert out["prevented_shown"] is True  # the page handles it, so the hash does not change and the router is not asked
    assert out["shown"]["active_id"] == "results-title"
    assert out["shown"]["hash"] == out["before"]["hash"] and out["shown"]["title"] == out["before"]["title"] and out["shown"]["views"] == ["analyze"]


def test_the_skip_link_still_leads_somewhere_when_no_results_are_shown(a11y):
    out = a11y("skip_results")
    assert out["results_hidden_now"] and "present phenotype" in out["status_text"]
    assert out["prevented_hidden"] is True
    assert out["hidden_state"]["active_id"] == "results-region"  # the block that holds the status line
    assert out["hidden_state"]["views"] == ["analyze"] and out["hidden_state"]["hash"] == out["before"]["hash"]


def test_each_term_has_a_named_radio_group_with_two_labelled_options(a11y):
    out = a11y("status_options", terms=FIVE[:3])
    assert out["page_errors"] == []
    assert len(out["groups"]) == 3
    for g in out["groups"]:
        assert g["group_role"] == "radiogroup" and g["group_label"] == f"{g['name']} status"
        assert [o["label"] for o in g["options"]] == ["Present", "Absent"]
        assert {o["type"] for o in g["options"]} == {"radio"} and len({o["name"] for o in g["options"]}) == 1  # one group
        assert [o["checked"] for o in g["options"]] == [True, False]
        assert g["options"][1]["described_by"] == "absent-note" and g["pressed_buttons"] == 0
    assert len({g["options"][0]["name"] for g in out["groups"]}) == 3  # one group per term, not one group for the list


def test_a_keyboard_change_of_status_keeps_focus_on_the_option_and_updates_the_list(a11y):
    out = a11y("status_options", terms=FIVE[:3])
    absent = out["after_absent"]
    assert absent["is_absent_control"] and absent["checked"] and not absent["present_checked"]
    assert [o["checked"] for o in absent["groups"][1]["options"]] == [False, True] and absent["groups"][1]["row_absent"]
    assert [g["row_absent"] for g in absent["groups"]] == [False, True, False]  # the other rows are untouched
    assert absent["counts"] == "2 present, 1 absent"
    present = out["after_present"]
    assert present["is_present_control"] and present["checked"] and present["counts"] == "3 present, 0 absent"
    assert out["after_mouse"]["counts"] == "2 present, 1 absent"
