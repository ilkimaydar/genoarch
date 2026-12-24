"""F01: when the open-world test abstains, the page shows a refusal, not a ranking.

The abstained state replaces the headline (top gene and top disease) with one plain sentence, folds the ranked tables and the evidence behind a
"Show candidates anyway" button (aria-expanded, aria-controls), says what to do next, and carries `status` as a top-level field of the result
and of the export. Nothing is removed: the tables stay in the page and in the export. The DOM tests need jsdom (see tests/js/conftest.py).
"""
from __future__ import annotations

# Synthetic mini fixture, shipped calibration, 100 random patients: the first pair gives p = 1.000 (abstain), the second p = 0.010 (answered).
ABSTAIN = ["HP:0001083", "HP:0000545"]
ANSWER = ["HP:0001166", "HP:0001083"]


def test_an_abstained_result_is_a_refusal_with_the_candidates_folded(dom):
    out = dom("analyze_terms", terms=ABSTAIN)
    assert out["page_errors"] == [] and out["status_error"] is False
    assert out["result_status"] == "abstained" and out["refusal_hidden"] is False
    assert "match no disease better than random phenotype sets" in out["refusal_text"] and "no top gene or disease is shown" in out["refusal_text"]
    assert "add more specific phenotype terms" in out["refusal_next"]
    # one sentence replaces the headline: the two rows are gone, the test row and the settings stay
    assert "Top gene" not in out["summary_labels"] and "Top disease" not in out["summary_labels"]
    assert "Open-world test" in out["summary_labels"] and "Settings" in out["summary_labels"]
    # the ranked tables and the evidence are folded behind a real button that says what it controls
    assert out["candidates_hidden"] is True and out["evidence_hidden"] is True
    button = out["button"]
    assert button["text"] == "Show candidates anyway" and button["type"] == "button"
    assert button["expanded"] == "false" and button["controls_exist"] is True and "candidates" in button["controls"]
    assert "evidence-section" in button["controls"]
    # nothing is removed from the page
    assert out["gene_rows"] > 0 and out["disease_rows"] > 0
    # the next-phenotype list stays visible: it is how the user follows the next-step line
    assert out["next_rows"] > 0
    # the live region says the same thing, without naming a candidate
    assert "No top gene or disease is shown" in out["announce"] and "Top gene" not in out["announce"]


def test_an_answered_result_keeps_the_headline_and_shows_the_tables(dom):
    out = dom("analyze_terms", terms=ANSWER)
    assert out["result_status"] == "answered" and out["refusal_hidden"] is True
    assert "Top gene" in out["summary_labels"] and "Top disease" in out["summary_labels"]
    assert out["candidates_hidden"] is False and out["evidence_hidden"] is False
    assert out["announce"].startswith("Ranking updated. Top gene")


def test_show_candidates_anyway_unfolds_and_the_state_is_kept_only_while_abstained(dom):
    out = dom("refusal_flow", abstain_terms=ABSTAIN, answer_terms=ANSWER)
    steps = out["steps"]
    assert steps["abstained"]["button"]["expanded"] == "false" and steps["abstained"]["candidates_hidden"] is True
    expanded = steps["expanded"]
    assert expanded["button"]["expanded"] == "true"
    assert expanded["candidates_hidden"] is False and expanded["evidence_hidden"] is False
    assert expanded["refusal_hidden"] is False  # the sentence stays above the tables
    assert "Top gene" not in expanded["summary_labels"]  # the headline does not come back
    assert expanded["confidence_note"] and "calibrated on the full index" in expanded["confidence_note"]  # the note sits with the tables
    # another analysis of the same terms (a different permutation size) is still abstained: the choice is kept
    kept = steps["rerun_expanded"]
    assert kept["result_status"] == "abstained" and kept["button"]["expanded"] == "true" and kept["candidates_hidden"] is False
    # an answered result needs no fold, and the next abstention starts folded again
    assert steps["answered"]["candidates_hidden"] is False and steps["answered"]["refusal_hidden"] is True
    again = steps["abstained_again"]
    assert again["result_status"] == "abstained" and again["button"]["expanded"] == "false" and again["candidates_hidden"] is True


def test_the_export_carries_status_and_every_candidate(dom):
    out = dom("refusal_flow", abstain_terms=ABSTAIN, answer_terms=ANSWER)
    export = out["export"]  # taken while the page is abstained and folded
    assert export["status"] == "abstained" and list(export)[:4] == ["format", "schema_version", "engine", "status"]  # F37 puts format and schema_version first
    assert export["uncertainty"]["open_world"]["abstain"] is True
    assert len(export["genes"]) > 0 and len(export["diseases"]) > 0 and len(export["evidence"]) > 0
    assert len(export["next_phenotypes"]) > 0


def test_the_page_derives_status_when_a_server_result_lacks_the_field(dom):
    # The FastAPI response model drops fields it does not declare, so server results can arrive without `status`.
    out = dom("status_without_field", terms=ABSTAIN)
    assert out["snapshot"]["result_status"] == "abstained" and out["snapshot"]["candidates_hidden"] is True
    assert out["export"]["status"] == "abstained"
