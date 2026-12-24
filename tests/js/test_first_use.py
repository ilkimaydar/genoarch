"""F05 (UX01): the page starts with an empty phenotype list and offers the example sets as buttons; an example is labelled as one; the rows of the
Diseases table that need care are marked in text and by a dashed edge; the "Without a linked gene" line says what it means in plain words.

The DOM tests boot the real web/index.html and web/js/*.js in jsdom (skipped with a message when jsdom is absent; see tests/js/conftest.py). The page
helpers run under Node (tests/js/firstuse_check.mjs). Inputs are the synthetic mini fixture, ids written here, and the committed index for the
cases that name real entries (the Marfan-like example set). No patient data is used. No real browser is used here: this is jsdom, not a browser test."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
REAL_INDEX = ROOT / "web" / "data" / "index.json.gz"
REAL_CAL = ROOT / "web" / "data" / "calibration.json"
WEB = ROOT / "web"


@pytest.fixture(scope="module")
def check(node, tmp_path_factory):
    """check(scenario, **spec) -> dict: one scenario of tests/js/firstuse_check.mjs."""
    work = tmp_path_factory.mktemp("firstuse")
    cache: dict[str, dict] = {}

    def run(scenario: str, **spec) -> dict:
        key = scenario + json.dumps(spec, sort_keys=True)
        if key not in cache:
            spec_file = work / f"{len(cache)}_{scenario}.json"
            spec_file.write_text(json.dumps(spec))
            cmd = [node, str(ROOT / "tests" / "js" / "firstuse_check.mjs"), scenario, str(spec_file)]
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=240)
            assert proc.returncode == 0, proc.stderr[-3000:]
            cache[key] = json.loads(proc.stdout)
        return json.loads(json.dumps(cache[key]))
    return run


@pytest.fixture(scope="module")
def real(check):
    if not REAL_INDEX.exists():
        pytest.skip("real index not built (run make index)")
    return check("real_examples", indexPath=str(REAL_INDEX), calibrationPath=str(REAL_CAL))


# ------------------------------------------------------------------ the first-load state
def test_the_page_starts_empty_and_runs_no_analysis_until_the_visitor_asks(dom):
    out = dom("first_use_flow")
    boot = out["boot"]
    assert out["page_errors"] == []
    assert boot["terms"] == [] and boot["results_hidden"] is True
    assert boot["renders"] == 0 and boot["summary_text"] == ""  # no ranking was drawn
    assert boot["input_status"] == "" and boot["example_note_hidden"] is True and boot["example_note"] == ""
    assert "analyze" not in out["requests_at_boot"]


def test_the_example_sets_are_buttons_that_can_be_pressed_from_the_keyboard(dom):
    out = dom("first_use_flow")
    assert [(b["key"], b["label"]) for b in out["buttons"]] == [
        ("marfan", "Marfan-like"), ("seizures", "Febrile and myoclonic seizures"), ("nonspecific", "Nonspecific delay")]
    assert all(b["tag"] == "BUTTON" and b["type"] == "button" for b in out["buttons"])  # native buttons: Enter and Space work without extra script


def test_choosing_an_example_says_that_it_is_an_example_and_not_a_patient(dom):
    out = dom("first_use_flow")
    ex = out["example"]
    assert len(ex["terms"]) == 5 and ex["results_hidden"] is False
    assert ex["input_status"] == ("Example phenotype set “Marfan-like” loaded: 5 HPO terms chosen for this page, not a patient. "
                                  "Clear all phenotypes removes them.")
    assert ex["example_note_hidden"] is False
    assert ex["example_note"] == "Example phenotype set “Marfan-like”: terms chosen for this page, not a patient."
    # the line under the box is read aloud (a polite live region); the note above the list is not, so the sentence is announced once
    assert out["example_status_region"] == {"role": "status", "live": "polite", "note_live": None, "note_role": None}


def test_the_label_goes_as_soon_as_the_list_is_no_longer_the_example(dom):
    out = dom("first_use_flow")
    assert out["after_remove"]["example_note_hidden"] is True and out["after_remove"]["example_note"] == ""  # one term removed: no longer the example
    assert len(out["after_remove"]["terms"]) == 4
    assert out["example_again"]["example_note_hidden"] is False
    assert out["after_clear"]["example_note_hidden"] is True and out["after_clear"]["terms"] == [] and out["after_clear"]["results_hidden"] is True


def test_the_label_is_printed_with_the_list_and_the_status_line_is_not():
    css = (WEB / "css" / "app.css").read_text()
    printed = re.search(r"@media print\s*\{(.*?)\n\}", css, re.S).group(1)
    hidden = re.search(r"\n\s*\.skip,(.*?)\{ display: none; \}", printed, re.S).group(1)
    assert "#input-status" in hidden and "example-note" not in hidden  # the printout keeps the sentence that says the list is an example
    assert 'id="example-note"' in (WEB / "index.html").read_text()


# ------------------------------------------------------------------ marks on the Diseases table
def test_rows_without_a_linked_gene_are_marked_in_text_and_by_a_dashed_edge(dom):
    out = dom("first_use_flow")["example"]
    rows = {r["id"]: r for r in out["rows"]}
    assert len(rows) >= 5
    gene_less = {i for i, r in rows.items() if r["genes"] == "no linked gene"}
    assert gene_less == {"DECIPHER:1", "OMIM:100004"}  # the two synthetic entries of the mini fixture that have no gene
    for i, r in rows.items():
        marked = "no-gene" in r["classes"]
        assert marked == (i in gene_less)
        assert [f["text"] for f in r["flags"] if "flag-nogene" in f["classes"]] == (["no linked gene"] if marked else [])
    assert out["legend_hidden"] is False
    assert out["legend"].startswith("A dashed edge and the label “no linked gene” mark a disease with no gene linked in this index; "
                                    "its probability goes to no gene.")


def test_the_dashed_edge_is_a_rule_of_the_stylesheet_and_does_not_depend_on_colour():
    css = (WEB / "css" / "app.css").read_text()
    assert re.search(r"tr\.no-gene td:first-child\s*\{[^}]*border-left-style:\s*dashed", css)
    # a label with its own outline, not a colour only
    assert re.search(r"\.flag-dup\s*\{[^}]*border-style:\s*solid", css) and re.search(r"\.flag\s*\{[^}]*border:\s*1px dashed", css)


def test_the_without_a_linked_gene_line_says_what_it_means_in_plain_words(dom, check):
    row = dom("first_use_flow")["example"]["no_gene_row"]
    share = row.split(" ")[0]
    assert re.fullmatch(r"\d+%|\d+\.\d%|<0\.1%", share)
    expected = re.sub(r"<[^>]+>", "", check("sentences")["no_gene"]).replace("49%", share, 1)
    assert row == expected
    assert "of the disease probability sits on diseases that have no gene linked in this index" in row
    assert "the genes’ probabilities together fall short of 100% by the same amount" in row
    assert "marked “no linked gene” in the Diseases table" in row


def test_the_marfan_like_set_on_the_committed_index_marks_both_entries_that_share_a_name(dom):
    if not REAL_INDEX.exists():
        pytest.skip("real index not built (run make index)")
    out = dom("first_use_flow", indexPath=str(REAL_INDEX))
    assert out["page_errors"] == []
    rows = {r["id"]: r for r in out["example"]["rows"]}
    orpha, omim = rows["ORPHA:558"], rows["OMIM:154700"]  # both are named "Marfan syndrome": the index lists them separately
    assert orpha["name"] == omim["name"] == "Marfan syndrome"
    assert "no-gene" in orpha["classes"] and "no-gene" not in omim["classes"]
    # the name column comes before the genes column, so the label of the name is first
    assert [f["text"] for f in orpha["flags"]] == ["possible duplicate", "no linked gene"]
    assert [f["text"] for f in omim["flags"]] == ["possible duplicate"]
    assert orpha["line"] == "possible duplicate Same name as OMIM:154700, listed separately in the index."
    assert omim["line"] == "possible duplicate Same name as ORPHA:558, listed separately in the index."
    assert "Possible duplicate” marks a disease whose name another source also lists" in out["example"]["legend"]
    assert "the index does not merge OMIM, Orphanet and DECIPHER entries" in out["example"]["legend"]


# ------------------------------------------------------------------ the pure helpers
def test_the_marks_follow_the_name_in_the_sources_that_take_part_in_the_ranking(check):
    out = check("flags_synthetic")
    by = lambda flags: {f["id"]: f for f in flags}  # noqa: E731
    allf, omim = by(out["all"]), by(out["omim"])
    # case and punctuation do not matter
    assert allf["OMIM:900001"] == {"id": "OMIM:900001", "no_gene": False, "same_name": ["ORPHA:900001", "DECIPHER:900001"]}
    assert allf["ORPHA:900001"] == {"id": "ORPHA:900001", "no_gene": True, "same_name": ["OMIM:900001", "DECIPHER:900001"]}
    assert allf["OMIM:900002"]["no_gene"] is True and allf["OMIM:900002"]["same_name"] == []
    assert allf["OMIM:900003"]["same_name"] == []  # two entries of one source with one name are not marked: the finding is about different sources
    assert allf["ORPHA:900005"]["same_name"] == []
    assert omim["OMIM:900001"]["same_name"] == ["DECIPHER:900001"]  # with the OMIM-and-DECIPHER setting an Orphanet entry cannot split any probability
    assert [f["same_name"] for f in out["no_universe"]][:2] == [["ORPHA:900001", "DECIPHER:900001"], ["OMIM:900001", "DECIPHER:900001"]]
    assert all(f["same_name"] == [] for f in out["no_kb"])  # a result from a server whose index this page does not hold gets no name marks
    assert out["universes"] == {"omim": ["OMIM", "DECIPHER"], "all": ["OMIM", "DECIPHER", "ORPHA"]}
    assert out["keys"] == ["marfan syndrome", "marfan syndrome", "marfan syndrome", "", ""]
    assert out["ids"] == ["A:1", "A:1, A:2, A:3", "A:1, A:2, A:3 and 2 more"]


def test_the_fixed_sentences(check):
    s = check("sentences")
    assert s["no_gene"] == (
        '<span class="mono">49%</span> of the disease probability sits on diseases that have no gene linked in this index. That share goes to no gene, '
        "so the genes’ probabilities together fall short of 100% by the same amount. "
        "Rows of these diseases are marked “no linked gene” in the Diseases table.")
    assert s["legend_none"] == "" and s["legend_gene_only"].count("“Possible duplicate”") == 0 and s["legend_dup_only"].count("dashed edge") == 0
    assert s["legend_both"] == s["legend_gene_only"] + " " + s["legend_dup_only"]
    assert s["example_one"] == "Example phenotype set “Test set” loaded: 1 HPO term chosen for this page, not a patient. Clear all phenotypes removes it."
    assert s["example_many"] == "Example phenotype set “Test set” loaded: 3 HPO terms chosen for this page, not a patient. Clear all phenotypes removes them."
    assert s["example_note"] == "Example phenotype set “Test set”: terms chosen for this page, not a patient."


def test_the_sentence_about_the_missing_gene_share_is_true_on_the_committed_index(real):
    """What the line says: the genes' probabilities fall short of 100% by the share without a linked gene (all three example sets, both source settings)."""
    for key, by_universe in real.items():
        for universe, r in by_universe.items():
            assert abs(r["disease_sum"] - 1.0) < 1e-9, (key, universe)
            assert abs(r["gene_sum"] - (1.0 - r["no_known_gene_mass"])) < 1e-9, (key, universe)
            assert r["n_genes"] > 4000 and r["n_diseases"] > 8000


def test_the_index_does_list_an_omim_and_an_orphanet_entry_of_one_name_next_to_each_other(real):
    top = real["marfan"]["all"]["top15"]
    pairs = {(d["id"], tuple(d["same_name"])) for d in top if d["same_name"]}
    assert ("ORPHA:558", ("OMIM:154700",)) in pairs and ("OMIM:154700", ("ORPHA:558",)) in pairs
    omim_only = real["marfan"]["omim"]["top15"]
    assert not any(d["id"].startswith("ORPHA:") for d in omim_only)  # the OMIM-and-DECIPHER setting leaves Orphanet out of the ranking
