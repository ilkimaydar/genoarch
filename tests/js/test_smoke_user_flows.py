"""F35: a smoke suite of what a person sees and can do, seeded from the probe scripts of the earlier groups.

One short test per behaviour the probes looked at: paste, an entry that is not an identifier, a patient the test refuses to rank, a missing calibration
file, the skip link, and where keyboard focus goes. Each runs twice, on the page's own thread and with the background worker (F31), and must give the same
visible outcome. They use the DOM harness (jsdom, tests/js/conftest.py); the deeper assertions are in the files of the groups that built each behaviour.
Inputs are SYNTHETIC (the mini fixture) except where the repository's committed index is named.
"""
from __future__ import annotations

import pytest

MODES = ["page thread", "worker"]
ARACHNODACTYLY = "HP:0001166"
ABSTAIN = ["HP:0001083", "HP:0000545"]  # the mini fixture's patient whose best score is not better than random phenotype sets
ANSWER = ["HP:0001166", "HP:0001083"]


def flow(dom, mode, name, **spec):
    if mode == "worker":
        spec["workers"] = True
    return dom(name, **spec)


@pytest.mark.parametrize("mode", MODES)
def test_pasting_an_identifier_adds_it_says_so_and_shows_a_ranking(dom, mode):
    out = flow(dom, mode, "paste_flow", steps=[{"name": "single", "text": ARACHNODACTYLY, "clear": True, "analysis": True}])
    single = out["steps"][0]
    assert out["page_errors"] == []
    assert [t["id"] for t in single["terms"]] == [ARACHNODACTYLY] and single["result_hidden"] is False
    assert single["status_line"] == "Added 1 phenotype: Arachnodactyly (HP:0001166). The list now has 1 phenotype."


@pytest.mark.parametrize("mode", MODES)
def test_an_entry_that_is_not_an_hpo_identifier_is_named_and_nothing_is_analysed(dom, mode):
    out = flow(dom, mode, "paste_flow", steps=[{"name": "nothing", "text": "OMIM:154700 99999", "clear": True}])
    nothing = out["steps"][0]
    assert nothing["renders"] == 0 and nothing["terms"] == []
    assert "No phenotype was added. Skipped 2 entries" in nothing["status_line"]
    assert "OMIM:154700 (not an HPO identifier" in nothing["status_line"] and "99999 (a number without the HP: prefix" in nothing["status_line"]


@pytest.mark.parametrize("mode", MODES)
def test_a_patient_the_test_refuses_to_rank_sees_a_sentence_and_no_top_gene_until_asked(dom, mode):
    steps = flow(dom, mode, "refusal_flow", abstain_terms=ABSTAIN, answer_terms=ANSWER)["steps"]
    refused = steps["abstained"]
    assert refused["result_status"] == "abstained" and refused["refusal_hidden"] is False
    assert refused["candidates_hidden"] is True and refused["button"]["expanded"] == "false"
    assert "Top gene" not in refused["summary_labels"] and "Top disease" not in refused["summary_labels"]
    shown = steps["expanded"]
    assert shown["candidates_hidden"] is False and "Top gene" not in shown["summary_labels"]  # the tables come back, the headline does not
    answered = steps["answered"]
    assert answered["result_status"] == "answered" and "Top gene" in answered["summary_labels"] and answered["refusal_hidden"] is True


@pytest.mark.parametrize("mode", MODES)
def test_a_missing_calibration_file_stops_the_page_and_says_why(dom, mode):
    out = flow(dom, mode, "calibration_boot", calibration="missing")
    assert out["status_error"] is True and "calibration file" in out["status"] and "could not be loaded (HTTP 404)" in out["status"]
    assert out["results_hidden"] is True and out["gene_rows"] == 0 and out["results_hidden_after_example"] is True


@pytest.mark.parametrize("mode", MODES)
def test_the_skip_link_focuses_the_main_content_and_keeps_the_view(dom, mode):
    rec = flow(dom, mode, "skip_link")["method"]
    after = rec["after_click"]
    assert after["active_id"] == "main" and after["hash"] == "#method" and after["views"] == ["method"] and after["title"] == "Method | Genoarch"


@pytest.mark.parametrize("mode", MODES)
def test_keyboard_focus_follows_the_action_and_is_not_dragged_by_a_mouse_click(dom, mode):
    out = flow(dom, mode, "focus_after_actions")
    assert out["page_errors"] == []
    ruled = out["rule_out"]
    assert ruled["active"]["tag"] == "BUTTON" and ruled["active"]["exclude"] == "0"  # the next row's Rule out button
    assert ruled["announce"].startswith(f"Ruled out {ruled['ruled']}. Ranking updated.")
    assert out["rule_out_last"]["active"]["id"] == "results-title"  # no next row: the heading
    assert out["mouse"]["active"]["tag"] == "BODY"  # a mouse click is announced but focus is not moved
