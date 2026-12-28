"""F12: a negated or multi-word query no longer pre-selects a suggestion.

The search lists terms that have a word starting with each word typed, so "no seizures" lists "Nocturnal seizures", and the first suggestion used to
be pre-selected: Enter added it as Present. Now the first suggestion is pre-selected only for an identifier, for one word that is not a negation
(and not a term that no disease is annotated to), or for a query that is exactly the name or a synonym of the first suggestion. In every other case
nothing is selected, Enter adds nothing and says so, and the line under the box says how to record a negated finding: search for the finding itself
and press Absent.

The mini checks use the synthetic mini fixture. The regression checks for "no seizures" use the committed index, because the mini fixture has no term
whose word starts with "no".
"""
from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
REAL_INDEX = ROOT / "web" / "data" / "index.json.gz"
needs_real_index = pytest.mark.skipif(not REAL_INDEX.exists(), reason="web/data/index.json.gz is not present")


def typed(pure, queries, **kw):
    return {r["query"]: r for r in pure("typed_queries", queries=queries, **kw)}


@needs_real_index
def test_no_seizures_no_longer_selects_a_seizure_term(pure):
    r = typed(pure, ["no seizures"], real=True)["no seizures"]
    assert r["hits"], "the search should still list terms for the query: only the pre-selection changed"
    assert "seizure" in r["names"][0].lower()  # the term that used to be selected and added as Present on Enter (the review found Nocturnal seizures)
    assert r["active"] == -1
    assert "None is selected: use the Down arrow key to choose one, then press Enter." in r["message"]
    assert "To record that it is absent, search for “seizures”, choose the term, then press Absent." in r["message"]


@needs_real_index
@pytest.mark.parametrize("query", ["no seizures", "not seizures", "without seizures", "absent seizures", "never had seizures", "negative for seizures",
                                   "no speech", "denies ataxia"])
def test_negated_queries_never_pre_select(pure, query):
    r = typed(pure, [query], real=True)[query]
    assert r["negated"] is True and r["active"] == -1
    assert "search for" in r["message"] and "press Absent" in r["message"]


def test_multi_word_queries_that_are_not_exact_names_do_not_pre_select(pure):
    out = typed(pure, ["ectopia le", "disproportionate tall", "focal seiz", "aortic root"])
    for query, r in out.items():
        assert r["hits"] and r["active"] == -1 and r["negated"] is False, query
        assert "None is selected" in r["message"] and "press Absent" not in r["message"]


@pytest.mark.parametrize("query", ["Ectopia lentis", "ectopia   LENTIS", "Long slender fingers", "nearsightedness", "Focal seizure", "Aortic root aneurysm."])
def test_a_query_that_is_exactly_a_name_or_synonym_is_pre_selected(pure, query):
    r = typed(pure, [query])[query]
    assert r["active"] == 0, query
    assert r["message"].count("The first is selected: press Enter to add it") == 1


@pytest.mark.parametrize("query", ["seizure", "arach", "HP:0001166", "http://purl.obolibrary.org/obo/HP_0001166", "ecto", "my"])
def test_one_word_or_an_identifier_is_pre_selected_as_before(pure, query):
    r = typed(pure, [query])[query]
    assert r["hits"] and r["active"] == 0, query


def test_a_word_that_only_starts_like_a_negation_is_a_word_being_typed(pure):
    for query in ["no", "non", "not", "free", "without"]:
        r = typed(pure, [query])[query]
        assert r["negated"] is False, query  # one word cannot be a negated finding; it may be the start of "nose" or "nocturnal"


@needs_real_index
def test_a_term_with_a_negation_word_in_its_own_name_is_pre_selected_when_typed_exactly(pure):
    out = typed(pure, ["Absent speech", "absent speech"], real=True)
    for query, r in out.items():
        assert r["names"][0] == "Absent speech" and r["active"] == 0, query
        assert "negated finding" not in r["message"], query  # it is the name of a finding, not a negation of one


@needs_real_index
def test_a_term_no_disease_is_annotated_to_is_not_pre_selected_unless_typed_exactly(pure):
    r = typed(pure, ["ID"], real=True)["ID"]
    assert r["hits"] and r["n_diseases"][0] == 0 and r["active"] == -1
    exact = typed(pure, [r["names"][0]], real=True)[r["names"][0]]
    assert exact["names"][0] == r["names"][0] and exact["active"] == 0


# ---------------------------------------------------------------- the page


@needs_real_index
def test_the_page_does_not_add_a_term_when_enter_is_pressed_after_a_negated_query(dom):
    steps = [
        {"name": "negated", "type": "no seizures", "clear": True},
        {"name": "enter", "key": "Enter"},
        {"name": "down", "key": "ArrowDown"},
        {"name": "single", "type": "intellectual disability"},
        {"name": "enter single", "key": "Enter"},
    ]
    out = dom("typed_flow", indexPath=str(REAL_INDEX), steps=steps)
    assert out["page_errors"] == []
    negated, enter, down, single, entered = out["steps"]
    # the suggestions are shown, but none is selected: no aria-activedescendant, no option marked selected
    assert negated["options"] and negated["list_hidden"] is False and negated["active_id"] is None and negated["selected"] == 0
    assert "None is selected" in negated["status_line"] and "press Absent" in negated["status_line"]
    # Enter adds nothing and says why; the list of phenotypes is unchanged
    assert enter["terms"] == [] and enter["status_line"].startswith("No suggestion is selected. Press the Down arrow key to choose one, then press Enter.")
    assert enter["prevented"] is True and enter["value"] == "no seizures"
    # the Down arrow key selects the first suggestion, as it always did
    assert down["active_id"] == "opt-0" and down["selected"] == 1 and down["terms"] == []
    # one word, or an exact name: pre-selected, and Enter adds it as present
    assert single["active_id"] == "opt-0" and single["selected"] == 1
    assert [(t["name"], t["status"]) for t in entered["terms"]] == [("Intellectual disability", "present")]
    assert entered["status_line"] == "Added Intellectual disability (HP:0001249) as present."
