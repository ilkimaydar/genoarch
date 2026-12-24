"""F08: typed input that matches nothing is no longer met with silence.

Under the search box a role=status line says what the box did with what was typed: how many suggestions there are, or that no term matches (and
why, for an unknown or non-phenotype identifier, a bare number, an invalid identifier), and what to try. Quotes, trailing punctuation, an HPO web
address and the HPO: prefix are cleaned before the search. The accepted formats are written under the box and the box points to them.

Inputs are SYNTHETIC: HPO ids and names of the synthetic mini fixture. The real-index checks use the committed index and only HPO terms.
"""
from __future__ import annotations

import pytest

ARACHNODACTYLY = "HP:0001166"


def typed(pure, queries, **kw):
    return pure("typed_queries", queries=queries, **kw)


@pytest.mark.parametrize("query", [
    "HP:0001166", "HP:0001166,", "HP:0001166.", "hp:0001166", "HPO:0001166", "hpo_0001166", "HP_0001166", "HP 0001166", "0001166", ' "HP:0001166" ',
    "(HP:0001166)", "http://purl.obolibrary.org/obo/HP_0001166", "https://hpo.jax.org/browse/term/HP:0001166",
])
def test_an_identifier_in_any_common_form_finds_its_term(pure, query):
    (r,) = typed(pure, [query])
    assert r["kind"] == "id" and r["status"] == "ok" and r["hits"] == [ARACHNODACTYLY]
    assert r["message"] == "1 suggestion: Arachnodactyly (HP:0001166). Press Enter to add it."


def test_trailing_punctuation_and_quotes_are_cleaned_from_a_name(pure):
    clean, dotted, quoted, bracketed = typed(pure, ["arachnodactyly", "arachnodactyly.", '"arachnodactyly",', "(arachnodactyly)"])
    assert clean["hits"] == dotted["hits"] == quoted["hits"] == bracketed["hits"] == [ARACHNODACTYLY]
    assert dotted["text"] == quoted["text"] == bracketed["text"] == "arachnodactyly"
    kept, = typed(pure, ["Ectopia lentis (note)", "Seizure)"])[:1]  # a closing bracket with its opening one stays; one without is dropped
    assert kept["text"] == "Ectopia lentis (note)" and typed(pure, ["Seizure)"])[0]["text"] == "Seizure"


@pytest.mark.parametrize("query, fragments", [
    ("1166", ["A number alone is not read as an HPO identifier", "HP:0001166"]),
    ("12", ["A number alone is not read"]),
    ("HP:0000006", ["HP:0000006 is Autosomal dominant inheritance", "not a phenotype term, so it cannot be added", "Phenotypic abnormality"]),
    ("HP:0000001", ["HP:0000001 is All", "cannot be added"]),
    ("HP:0099999", ["HP:0099999 is not in this index", "a term newer than this HPO release"]),
    ("HP:12345678", ["is not a valid HPO identifier", "seven digits"]),
    ("HP:0009999", ["HP:0009999 is an obsolete or alternate identifier", "replaced by Ectopia lentis (HP:0001083)"]),
    ("HP:0000999", ["HP:0000999 is an obsolete or alternate identifier", "replaced by Seizure (HP:0001250)"]),
    ("arachnodacyly", ["No HPO term matches “arachnodacyly”", "Try fewer or different words or a synonym", "not gene or disease names"]),
    ("FBN1", ["No HPO term matches “FBN1”", "phenotype terms, not gene or disease names"]),
    ("Marfan syndrome", ["No HPO term matches “Marfan syndrome”"]),
])
def test_input_that_cannot_be_added_says_why(pure, query, fragments):
    (r,) = typed(pure, [query])
    for fragment in fragments:
        assert fragment in r["message"], (query, r["message"])
    if r["status"] in ("not_phenotype", "unknown", "invalid") or r["kind"] == "number":
        assert r["hits"] == []


def test_no_typed_input_is_met_with_silence(pure):
    queries = ["1166", "HP:0000006", "HP:0099999", "HP:0001166,", "HP:0009999", "arachnodacyly", "FBN1", "no seizures", "seizure", "ect", "x", "long fingers",
               "http://purl.obolibrary.org/obo/HP_0001166", "HPO:0001166", "   zzz   ", "HP:", "HP"]
    for r in typed(pure, queries):
        assert r["message"], r
    assert typed(pure, ["", "   "])[0]["message"] == ""  # an empty box has nothing to report


def test_the_message_counts_suggestions_and_says_when_there_may_be_more(pure):
    (few,) = typed(pure, ["Seizure"])
    assert few["message"].startswith("3 suggestions. The first is selected: press Enter to add it, or use the Up and Down arrow keys to choose another.")
    (capped,) = typed(pure, ["a"], limit=3)
    assert capped["message"].startswith("3 suggestions shown; type more to narrow them.")
    (one,) = typed(pure, ["Ectopia"])
    assert one["message"].startswith("1 suggestion.")


def test_the_real_index_is_never_silent_for_the_inputs_the_review_tried(pure):
    """UX01 probes on the committed index: bare number, trailing comma, address, HPO: prefix, the inheritance term, an unknown id, the root of all
    terms, a typo, a clinical phrase, a gene symbol and a lay term."""
    queries = ["1166", "HP:0001166,", "http://purl.obolibrary.org/obo/HP_0001166", "HPO:0001166", "HP:0000006", "HP:9999999", "HP:0000001", "arachnodacyly",
               "child has trouble walking", "FBN1", "tall and thin", "HP:0000018"]
    results = typed(pure, queries, real=True)
    assert all(r["message"] for r in results)
    by_query = {r["query"]: r for r in results}
    assert by_query["HP:0001166,"]["hits"] == by_query["HPO:0001166"]["hits"] == by_query["http://purl.obolibrary.org/obo/HP_0001166"]["hits"] == ["HP:0001166"]
    assert "Autosomal dominant inheritance" in by_query["HP:0000006"]["message"] and "not in this index" in by_query["HP:9999999"]["message"]
    assert "is All" in by_query["HP:0000001"]["message"]
    assert "obsolete or alternate identifier" in by_query["HP:0000018"]["message"] and by_query["HP:0000018"]["hits"] == ["HP:0002839"]
    assert by_query["1166"]["hits"] == [] and by_query["FBN1"]["hits"] == []


# ---------------------------------------------------------------- the page


def test_the_page_says_what_it_did_with_typed_input_and_keeps_keyboard_use(dom):
    steps = [
        {"name": "no match", "type": "arachnodacyly"},
        {"name": "enter on no match", "key": "Enter"},
        {"name": "number", "type": "1166"},
        {"name": "id with comma", "type": "HP:0000545,", "clear": True},
        {"name": "add it", "key": "Enter"},
        {"name": "name", "type": "seizure"},
        {"name": "leave the box", "blur": True},
        {"name": "empty box", "type": ""},
    ]
    out = dom("typed_flow", steps=steps)
    assert out["page_errors"] == []
    attrs = out["attrs"]
    assert attrs["describedby"] == "term-help" and attrs["role"] == "combobox" and attrs["status_role"] == "status"
    for fragment in ("HP:0001166", "HP_0001166", "HPO:0001166", "one term name per line", "Phenopacket", "press Absent"):
        assert fragment in attrs["help"], fragment
    nomatch, enter, number, idc, add, name, leave, empty = out["steps"]
    assert nomatch["status_line"].startswith("No HPO term matches “arachnodacyly”") and nomatch["list_hidden"] is True and nomatch["active_id"] is None
    assert enter["status_line"].startswith("No HPO term matches “arachnodacyly”") and enter["terms"] == nomatch["terms"]  # Enter says it again and adds nothing
    assert number["status_line"].startswith("A number alone is not read as an HPO identifier") and number["list_hidden"] is True
    assert idc["status_line"] == "1 suggestion: Myopia (HP:0000545). Press Enter to add it." and idc["options"] and idc["expanded"] == "true"
    # Myopia is annotated to half of the synthetic diseases, so F14 appends its uninformative-term sentence to the line that says what was added
    assert add["status_line"].startswith("Added Myopia (HP:0000545) as present.") and "Uninformative term" in add["status_line"]
    assert add["value"] == "" and add["list_hidden"] is True and add["focus"] is True
    assert [t["id"] for t in add["terms"]] == ["HP:0000545"]
    assert name["status_line"].startswith("3 suggestions.") and len(name["options"]) == 3
    assert leave["status_line"].startswith("“seizure” is still in the search box and was not added.") and leave["terms"] == add["terms"]
    assert empty["status_line"] == "" and empty["list_hidden"] is True
