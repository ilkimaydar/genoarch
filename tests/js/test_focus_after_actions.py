"""F24: keyboard focus after a re-render (WCAG 2.4.3) and the announcement of the change.

Rule out, Present and Absent (in the next-phenotype table) and Restore re-render the page. After a keyboard activation focus moves to the next
row's action, or to the results heading when there is no next row, and the status region (#result-announce) says what changed. A keyboard
activation is a click with detail 0, as in the existing handlers; a mouse click is announced too but leaves focus alone. The tests need jsdom
(see tests/js/conftest.py).
"""
from __future__ import annotations

import pytest


# ---------------------------------------------------------------- F24
def test_there_is_a_results_heading_that_can_receive_focus(dom):
    assert dom("focus_after_actions")["heading"] == {"tag": "H2", "tabindex": "-1", "text": "Results"}


def test_rule_out_moves_focus_to_the_next_rows_rule_out_and_announces_it(dom):
    out = dom("focus_after_actions")
    step = out["rule_out"]
    assert step["diseases"] == out["initial"]["diseases"][1:]  # the ruled-out row is gone and the rows moved up
    assert step["active"]["tag"] == "BUTTON" and step["active"]["exclude"] == "0"
    assert step["active"]["label"] == f"Rule out {step['diseases'][0]}"
    assert step["announce"].startswith(f"Ruled out {step['ruled']}. Ranking updated.")


@pytest.mark.parametrize("status,step_name", [("present", "present"), ("absent", "absent")])
def test_present_and_absent_in_the_next_table_keep_focus_on_the_same_action_of_the_next_suggestion(dom, status, step_name):
    step = dom("focus_after_actions")[step_name]
    assert step["term"], "the fixture offers a suggestion to answer"
    assert step["active"]["tag"] == "BUTTON" and step["active"]["add"] and step["active"]["status"] == status
    assert step["active"]["label"] != f"Mark {step['term']} {status}"  # a new suggestion took the row, it is not the answered one
    assert step["announce"].startswith(f"Marked {step['term']} {status}. Ranking updated.")
    assert step["term"] in (step["terms"] if status == "present" else step["absent_terms"])


def test_ruling_out_the_last_row_moves_focus_to_the_results_heading(dom):
    step = dom("focus_after_actions")["rule_out_last"]
    assert step["ruled"] not in step["diseases"]
    assert step["active"]["id"] == "results-title" and step["active"]["tag"] == "H2"
    assert step["announce"].startswith(f"Ruled out {step['ruled']}. Ranking updated.")


def test_restore_moves_focus_to_the_next_restore_and_then_to_the_results_heading(dom):
    out = dom("focus_after_actions")
    assert len(out["excluded"]) == 2
    first, last = out["restore_first"], out["restore_last"]
    assert first["left"] == 1 and first["active"]["tag"] == "BUTTON" and first["active"]["unexclude"] == "0"
    assert first["active"]["label"] == f"Restore {out['excluded'][1]}"
    assert first["announce"].startswith(f"Restored {first['restored']}. Ranking updated.")
    assert last["left"] == 0 and last["box_hidden"] is True  # the list is gone, so the button cannot keep focus
    assert last["active"]["id"] == "results-title"
    assert last["announce"].startswith(f"Restored {last['restored']}. Ranking updated.")


def test_a_mouse_click_is_announced_but_does_not_move_focus(dom):
    step = dom("focus_after_actions")["mouse"]
    assert step["active"]["tag"] == "BODY"
    assert step["announce"].startswith(f"Ruled out {step['ruled']}. Ranking updated.")
    assert dom("focus_after_actions")["page_errors"] == []


def test_when_ruling_out_folds_the_tables_focus_goes_to_the_results_heading(dom):
    out = dom("focus_when_folded")
    assert out["start"] == {"status": "answered", "candidates_hidden": False}
    step = out["folded"]
    assert step["status"] == "abstained" and step["candidates_hidden"] is True  # the next row's button exists but is folded away
    assert step["active"]["id"] == "results-title"
    assert step["announce"].startswith(f"Ruled out {step['ruled']}. Result updated. No top gene or disease is shown")


def test_with_the_tables_shown_focus_goes_to_the_next_row_even_while_abstained(dom):
    out = dom("focus_when_folded")
    assert out["shown"] == {"candidates_hidden": False, "expanded": "true"}
    step = out["shown_then_rule_out"]
    assert step["status"] == "abstained" and step["candidates_hidden"] is False
    assert step["active"]["tag"] == "BUTTON" and step["active"]["exclude"] == "0"
    assert step["active"]["label"] != f"Rule out {step['ruled']}"
    assert step["announce"].startswith(f"Ruled out {step['ruled']}. Result updated.")
    assert out["page_errors"] == []


def test_focus_is_not_taken_from_a_control_the_user_has_already_moved_to(dom):
    out = dom("focus_not_stolen")["moved_on"]
    assert out["active"]["id"] == "term-search"
    assert out["announce"].startswith(f"Ruled out {out['ruled']}. Ranking updated.")
    assert dom("focus_not_stolen")["page_errors"] == []
