"""F14: a term annotated to a large share of the diseases is flagged as uninformative; no term is blocked.

The share is computed from the loaded index at run time (kb.cnt / kb.nD: the diseases annotated to the term or to a term below it). The default
share is exp(-eig_min_ic): the share at which the information content falls to eig_min_ic nats, which is the least the engine asks of a phenotype it
suggests as the next one to examine (eig_min_ic is 1.0 in the shipped calibration, so the default is 36.8%). The user can change the share under
Settings. The flag is a note on the term row, a sentence after a paste or a choice, a line in the summary and fields of the export. Nothing is
blocked: the term is added and the analysis runs.

Also here: the absent weight (F14, second half) outside the 0 to 10 range of its field is used as typed, and the page now says so.

The mini checks use the synthetic mini fixture (its terms are annotated to 1 to 6 of 6 diseases). The checks of the root term use the committed index.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
REAL_INDEX = ROOT / "web" / "data" / "index.json.gz"
needs_real_index = pytest.mark.skipif(not REAL_INDEX.exists(), reason="web/data/index.json.gz is not present")

PHENOTYPIC_ABNORMALITY, NERVOUS, MYOPIA, ARACHNODACTYLY, SEIZURE = "HP:0000118", "HP:0000707", "HP:0000545", "HP:0001166", "HP:0001250"


def calibration_with(mini_index, eig_min_ic):
    cal = json.loads((mini_index.parent / "calibration.json").read_text())
    cal.setdefault("constants", {})["eig_min_ic"] = eig_min_ic
    return cal


def test_the_default_share_is_exp_of_minus_eig_min_ic_of_the_loaded_calibration(pure, mini_index):
    for eig in (0.0, 0.5, 1.0, 2.0):
        out = pure("broad_terms", calibration=calibration_with(mini_index, eig), ids=[])
        assert out["eig_min_ic"] == eig and out["threshold"] == pytest.approx(math.exp(-eig), abs=1e-12)
    real = pure("broad_terms", real=True, ids=[])
    assert real["eig_min_ic"] == 1.0 and real["threshold"] == pytest.approx(0.36787944, abs=1e-8)


@needs_real_index
def test_the_share_is_computed_from_the_index_and_matches_the_stated_rule(pure):
    """Every term above the default share has an information content below eig_min_ic, and every other term has not: the default is exactly the
    point where the engine stops suggesting a term as the next phenotype."""
    out = pure("broad_terms", real=True, ids=[PHENOTYPIC_ABNORMALITY, NERVOUS, SEIZURE, ARACHNODACTYLY], equivalence=True)
    assert out["equivalence"]["n_mismatches"] == 0, out["equivalence"]["mismatches"]
    assert out["equivalence"]["above"] >= 10  # the broad system-level terms: a handful in this index
    root, nervous, seizure, arachno = (out["terms"][i] for i in (PHENOTYPIC_ABNORMALITY, NERVOUS, SEIZURE, ARACHNODACTYLY))
    assert root["share"] == 1.0 and root["n_diseases"] == root["n_index"] and root["uninformative"] is True and root["ic"] == 0
    assert nervous["uninformative"] is True and 0.5 < nervous["share"] < 0.8
    assert seizure["uninformative"] is False and arachno["uninformative"] is False
    assert seizure["share"] == pytest.approx(seizure["n_diseases"] / seizure["n_index"], abs=0)  # the share is the count over the index, nothing else


def test_a_given_share_replaces_the_default(pure):
    ids = ["HP:0000118", "HP:0000478", MYOPIA, ARACHNODACTYLY]
    low = pure("broad_terms", ids=ids, threshold=0.1)["terms"]
    high = pure("broad_terms", ids=ids, threshold=0.9)["terms"]
    assert [low[i]["uninformative"] for i in ids] == [True, True, True, True]
    assert [high[i]["uninformative"] for i in ids] == [True, False, False, False]  # only the root is annotated to every disease; nothing exceeds 100%
    assert low[MYOPIA]["share"] == high[MYOPIA]["share"] == 0.5  # 3 of the 6 diseases of the fixture


def test_a_paste_adds_every_term_and_says_which_are_uninformative(pure, mini_index):
    cal = calibration_with(mini_index, 1.0)
    cases = [{"name": "broad", "text": f"{PHENOTYPIC_ABNORMALITY} {MYOPIA} {ARACHNODACTYLY}"},
             {"name": "raised", "text": f"{PHENOTYPIC_ABNORMALITY} {MYOPIA} {ARACHNODACTYLY}", "opts": {"broadShare": 1.0}},
             {"name": "none", "text": f"{ARACHNODACTYLY} HP:0001083"}]
    out = pure("paste_plans", calibration=cal, cases=cases)
    broad = out["broad"]
    assert [a["id"] for a in broad["add"]] == [PHENOTYPIC_ABNORMALITY, MYOPIA, ARACHNODACTYLY]  # nothing is blocked
    assert [a["uninformative"] for a in broad["add"]] == [True, True, False]
    assert "Uninformative terms (annotated to more than 36.8% of the diseases in the index" in broad["message"]
    assert "Phenotypic abnormality (HP:0000118, 100.0%); Myopia (HP:0000545, 50.0%)" in broad["message"]
    assert "They were added; choose more specific terms if they fit." in broad["message"]
    assert [a["uninformative"] for a in out["raised"]["add"]] == [False, False, False] and "Uninformative" not in out["raised"]["message"]
    assert "Uninformative" not in out["none"]["message"] and all(a["share"] <= 0.368 for a in out["none"]["add"])


# ---------------------------------------------------------------- the page


def test_the_page_flags_uninformative_terms_on_the_row_in_the_summary_and_in_the_export(dom):
    paste = f"{PHENOTYPIC_ABNORMALITY} {MYOPIA} {ARACHNODACTYLY}"
    out = dom("settings_flow", export=True, steps=[
        {"name": "paste", "clear": True, "paste": paste},
        {"name": "raise", "set": {"selector": "#broad-input", "value": "60"}},
        {"name": "bad", "set": {"selector": "#broad-input", "value": "0"}},
        {"name": "restore", "click": "#reset-settings"},
    ])
    assert out["page_errors"] == []
    attrs = out["attrs"]["broad"]
    assert attrs["min"] == "1" and attrs["max"] == "100" and attrs["describedby"] == "broad-note"
    assert "Warn about terms annotated to more than" in attrs["label"]
    # the default share is the one computed from the calibration (1.0 nat -> 36.8%), said under the input, with the reason
    assert out["start"]["broad_value"] == "36.8"
    assert out["start"]["broad_note"].startswith("Default 36.8%: the share at which a term’s information content falls to 1 nat")
    assert "never blocked" in out["start"]["broad_note"]
    pasted, raised, bad, restored = out["steps"]
    rows = {t["id"]: t for t in pasted["terms"]}
    assert "Uninformative term: annotated to 6 of the 6 diseases in the index (100.0%)" in rows[PHENOTYPIC_ABNORMALITY]["text"]
    assert "Uninformative term: annotated to 3 of the 6 diseases in the index (50.0%)" in rows[MYOPIA]["text"]
    assert "Uninformative" not in rows[ARACHNODACTYLY]["text"]
    assert pasted["results_hidden"] is False  # the broad term did not stop the analysis
    # the summary and the sentence under the box say it too
    assert ("Uninformative terms (annotated to more than 36.8% of the diseases): Phenotypic abnormality (HP:0000118, 100.0%); Myopia (HP:0000545, 50.0%)."
            in pasted["summary"]["Phenotypes"])
    assert "Added 3 phenotypes:" in pasted["input_status"] and "Uninformative terms (annotated to more than 36.8%" in pasted["input_status"]
    # raising the share to 60% leaves only the root flagged
    assert raised["broad_value"] == "60" and "Uninformative" in {t["id"]: t for t in raised["terms"]}[PHENOTYPIC_ABNORMALITY]["text"]
    assert "Uninformative" not in {t["id"]: t for t in raised["terms"]}[MYOPIA]["text"]
    assert "Uninformative terms (annotated to more than 60.0% of the diseases): Phenotypic abnormality (HP:0000118, 100.0%)." in raised["summary"]["Phenotypes"]
    # a value outside 1 to 100 is refused with a message and the share stays
    assert bad["broad_note"] == "Enter a number from 1 to 100. The warning share stays at 60.0%."
    assert "Uninformative" in {t["id"]: t for t in bad["terms"]}[PHENOTYPIC_ABNORMALITY]["text"]
    # Restore fitted settings brings the default back
    assert restored["broad_value"] == "36.8" and "Uninformative" in {t["id"]: t for t in restored["terms"]}[MYOPIA]["text"]
    # the export records the share of every term and the share that was used
    terms = {t["resolved_id"]: t for t in out["export"]["input"]["terms"]}
    assert terms[PHENOTYPIC_ABNORMALITY]["share_of_diseases"] == 1.0 and terms[PHENOTYPIC_ABNORMALITY]["uninformative"] is True
    assert terms[MYOPIA]["n_diseases"] == 3 and terms[MYOPIA]["share_of_diseases"] == 0.5 and terms[ARACHNODACTYLY]["uninformative"] is False
    assert out["export"]["input"]["uninformative_share_above"] == pytest.approx(0.367879, abs=1e-6)
    assert out["export"]["input"]["uninformative_share_default"] == pytest.approx(0.367879, abs=1e-6)
    assert "a warning only, no term is blocked" in out["export"]["input"]["uninformative_rule"]


def test_a_broad_term_chosen_from_the_suggestions_is_added_with_a_warning(dom):
    steps = [{"name": "type", "type": "Myopia", "clear": True}, {"name": "enter", "key": "Enter"}]
    out = dom("typed_flow", steps=steps)
    _, entered = out["steps"]
    assert [t["id"] for t in entered["terms"]] == [MYOPIA]  # added, not blocked
    assert entered["status_line"].startswith("Added Myopia (HP:0000545) as present. Uninformative term (annotated to more than 36.8% of the diseases")
    assert "Myopia (HP:0000545, 50.0%)" in entered["status_line"]


@needs_real_index
def test_the_root_term_alone_is_flagged_on_the_real_index_and_still_analysed(dom):
    out = dom("settings_flow", indexPath=str(REAL_INDEX), steps=[{"name": "root", "clear": True, "paste": PHENOTYPIC_ABNORMALITY}])
    (step,) = out["steps"]
    (row,) = step["terms"]
    assert "Uninformative term: annotated to 12,865 of the 12,865 diseases in the index (100.0%)" in row["text"]
    assert step["results_hidden"] is False  # the analysis runs: the term was not blocked


def test_an_absent_weight_outside_the_range_of_the_field_is_used_as_typed_and_the_page_says_so(dom):
    out = dom("settings_flow", export=True, steps=[
        {"name": "high", "set": {"selector": "#beta-input", "value": "50"}},
        {"name": "back", "set": {"selector": "#beta-input", "value": "0.5"}},
    ])
    assert out["attrs"]["beta_note_role"] == "status" and out["start"]["beta_note"] == ""
    high, back = out["steps"]
    assert high["beta_note"] == "50 is outside the range this field offers (0 to 10). The analysis uses the value as entered."
    assert back["beta_note"] == ""
    assert out["export"]["settings"]["beta"] == 0.5
