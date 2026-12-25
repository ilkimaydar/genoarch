"""Tests of the information-content table, the scorer, the corpus index and the case lookup (5c)."""

from __future__ import annotations

import random

import pytest
from genoarch_casebook import (
    DEFAULT_TEXTS,
    STRATA,
    CaseDisease,
    CaseRecord,
    CorpusIndex,
    IcTable,
    LinkOut,
    OntologyTerm,
    Pin,
    S5cQuery,
    build_index,
    forbidden_key_paths,
    lookup,
    make_pin,
    score,
    shared_and_differing,
    stratum_of,
    verify_output_hash,
)
from genoarch_casebook.worked_example import KNOWLEDGE_ASOF, load_5c, run_5c
from pydantic import ValidationError

from .helpers import reference_hash, refused, spec_example, without_hashes

TREE = {
    "R": {"label": "root", "parent": None, "ic": 0.0},
    "A": {"label": "mid", "parent": "R", "ic": 1.0},
    "B": {"label": "b", "parent": "A", "ic": 2.0},
    "C": {"label": "c", "parent": "A", "ic": 2.5},
}


def leaf_ontology(n_leaves: int = 8) -> IcTable:
    terms = {"R": {"label": "root", "parent": None, "ic": 0.0}, "A": {"label": "mid", "parent": "R", "ic": 1.0}}
    terms.update({f"L{i}": {"label": f"leaf {i}", "parent": "A", "ic": 2.0} for i in range(1, n_leaves + 1)})
    return IcTable(terms)


def small_corpus(ontology: IcTable, cases: list[dict], floor: float = 1.0, **kwargs) -> CorpusIndex:
    return CorpusIndex(
        resource_id="syn_corpus",
        release_id="SYN-C-1",
        released_at="2026-01-01",
        date_quality="release",
        pub_id_type="SYNTHETIC_PUB",
        floor={stratum: floor for stratum in STRATA},
        cases=cases,
        **kwargs,
    )


def case(case_id: str, pub: str, terms: list[str], gene: str = "SYNGENE_A", disease: str = "SYN-D1") -> dict:
    return {"case_id": case_id, "pub": pub, "terms": terms, "genes": [gene], "disease": {"id": disease, "label": f"synthetic disease {disease}"}}


def run(ontology, corpus, terms, *, own=(), status="ANSWERED", pinned=True, masking=True, **kwargs):
    query = S5cQuery(query_id="Q-T", hpo_present=terms, s01_1d_status=status, own_publications=list(own), corpus_pin=corpus.pin() if pinned else None)
    return lookup(
        query,
        corpus if pinned else None,
        ontology,
        knowledge_asof=KNOWLEDGE_ASOF,
        ic_pin=make_pin("syn_ic", "SYN-IC-1", "2026-01-01", ontology),
        masking=masking,
        **kwargs,
    )


# ---------------------------------------------------------------- the table


def test_similarity_is_the_information_content_of_the_deepest_common_ancestor():
    table = IcTable(TREE)
    assert table.similarity("B", "B") == 2.0 and table.similarity("B", "C") == 1.0 and table.similarity("B", "A") == 1.0 and table.similarity("B", "R") == 0.0
    assert table.ancestors("B") == ("B", "A", "R") and "B" in table and "Z" not in table and len(table) == 4
    assert table.similarity("B", "C") == table.similarity("C", "B")


def test_table_digest_changes_with_any_value_and_not_with_key_order():
    table = IcTable(TREE)
    reordered = IcTable(dict(reversed(list(TREE.items()))))
    changed = IcTable(dict(TREE, C={"label": "c", "parent": "A", "ic": 2.6}))
    assert table.digest() == IcTable(TREE).digest() and changed.digest() != table.digest()
    assert reordered.digest() == table.digest()  # the order the terms were given in does not change the canonical hash


def test_table_negative_rules_o01_to_o06():
    with refused("O-01"):
        IcTable(dict(TREE, B={"label": "b", "parent": "NOPE", "ic": 2.0}))
    with refused("O-02"):
        IcTable({"R": {"label": "r", "parent": None, "ic": 0.0}, "X": {"label": "x", "parent": "Y", "ic": 1.0}, "Y": {"label": "y", "parent": "X", "ic": 1.0}})
    with refused("O-03"):
        IcTable(dict(TREE, B={"label": "b", "parent": "A", "ic": -1.0}))
    with refused("O-03"):
        OntologyTerm(label="x", parent=None, ic=float("nan"))
    with refused("O-04"):
        IcTable(dict(TREE, B={"label": "b", "parent": "A", "ic": 0.5}))  # an information content cannot fall going down the tree
    with refused("O-05"):
        IcTable(dict(TREE, Z={"label": "z", "parent": None, "ic": 0.0}))  # two roots
    with refused("O-06"):
        IcTable(dict(TREE, **{"has space": {"label": "z", "parent": "A", "ic": 2.0}}))


# ---------------------------------------------------------------- scorer


def test_stratum_of_follows_spec_4_4():
    assert [stratum_of(n) for n in (4, 5, 6, 8, 9, 12, 13, 40)] == ["4-5", "4-5", "6-8", "6-8", "9-12", "9-12", "13+", "13+"]
    with pytest.raises(ValueError):
        stratum_of(3)


def test_score_is_a_symmetric_best_match_average():
    table = IcTable(TREE)
    assert score(table, ["B", "C"], ["B", "C"]) == pytest.approx(2.25)
    assert score(table, ["B"], ["C"]) == pytest.approx(1.0)
    assert score(table, ["B", "C"], ["B"]) == score(table, ["B"], ["B", "C"])
    assert score(table, [], ["B"]) == 0.0 and score(table, ["B"], []) == 0.0


def test_shared_and_differing_uses_half_of_the_terms_own_information_and_a_cap():
    table = IcTable(TREE)
    shared, query_only, case_only = shared_and_differing(table, ["B"], ["C"])
    assert shared == [{"query_term": "B", "case_term": "C", "sim": 1.0}] and query_only == [] and case_only == ["C"]
    shared, query_only, case_only = shared_and_differing(table, ["B"], ["R"])
    assert shared == [] and query_only == ["B"] and case_only == []  # the root carries no information
    many = leaf_ontology(8)
    _, only_q, only_c = shared_and_differing(many, [f"L{i}" for i in range(1, 5)], ["R"], cap=2)
    assert len(only_q) == 2 and only_c == []


# ---------------------------------------------------------------- corpus


def test_case_and_corpus_negative_rules_cp01_to_cp07():
    good = case("c1", "p1", ["L1"])
    with refused("CP-01"):
        CaseRecord.model_validate(dict(good, case_id="has space"))
    with refused("CP-01"):
        CaseDisease(id="bad id", label="x")
    with refused("CP-02"):
        CaseRecord.model_validate(dict(good, genes=["bad gene"]))
    with refused("CP-03"):
        CaseRecord.model_validate(dict(good, terms=[]))
    with refused("CP-03"):
        CaseRecord.model_validate(dict(good, terms=["L1", "L1"]))
    floor = {stratum: 1.0 for stratum in STRATA}
    base = {
        "resource_id": "r",
        "release_id": "v",
        "released_at": "2026-01-01",
        "date_quality": "release",
        "pub_id_type": "SYNTHETIC_PUB",
        "floor": floor,
        "cases": [good],
    }
    assert CorpusIndex.model_validate(base)
    with refused("CP-04"):
        CorpusIndex.model_validate(dict(base, pub_id_type="DOI"))
    with refused("CP-05"):
        CorpusIndex.model_validate(dict(base, floor={"4-5": 1.0}))
    with refused("CP-05"):
        CorpusIndex.model_validate(dict(base, floor=dict(floor, **{"13+": -1.0})))
    with refused("CP-06"):
        CorpusIndex.model_validate(dict(base, cases=[good, good]))
    with refused("CP-07"):
        CorpusIndex.model_validate(dict(base, pub_id_type="PMID"))  # a PMID is made of digits
    assert CorpusIndex.model_validate(dict(base, pub_id_type="PMID", cases=[case("c1", "12345", ["L1"])]))


def test_corpus_pin_covers_cases_and_floor_so_a_changed_floor_changes_the_pin():
    ontology = leaf_ontology()
    cases = [case("c1", "p1", ["L1", "L2", "L3", "L4"])]
    first, second = small_corpus(ontology, cases, floor=1.0), small_corpus(ontology, cases, floor=1.5)
    assert first.pin() == small_corpus(ontology, cases, floor=1.0).pin() and first.pin().sha256 != second.pin().sha256
    assert first.masked_count(["p1"]) == 1 and first.masked_count(["p9"]) == 0 and first.masked_count([]) == 0


def test_build_index_keeps_five_fields_drops_the_rest_and_is_order_independent():
    ontology = leaf_ontology()
    rows = [
        {
            "case_id": "c2",
            "pub": "p2",
            "terms": ["L3", "L2", "L2", "UNKNOWN:1"],
            "genes": ["SYNGENE_B", "SYNGENE_B"],
            "disease": {"id": "SYN-D2", "label": "d2"},
            "age": 4,
            "sex": "F",
            "excluded": ["L5"],
            "free_text": "some narrative",
        },
        {"case_id": "c1", "pub": "p1", "terms": ["L1"], "genes": ["SYNGENE_A"], "disease": {"id": "SYN-D1", "label": "d1"}, "age": 9},
        {"case_id": "c3", "pub": "p3", "terms": ["UNKNOWN:2"], "genes": [], "disease": {"id": "SYN-D3", "label": "d3"}},
    ]
    kwargs = {
        "ontology": ontology,
        "resource_id": "syn_corpus",
        "release_id": "SYN-C-1",
        "released_at": "2026-01-01",
        "date_quality": "release",
        "floor": {stratum: 1.0 for stratum in STRATA},
        "pub_id_type": "SYNTHETIC_PUB",
    }
    report = build_index(rows, **kwargs)
    assert (report.n_rows, report.n_cases, report.n_without_usable_term, report.n_terms_dropped) == (3, 2, 1, 2)
    assert report.dropped_field_counts == {"age": 2, "excluded": 1, "free_text": 1, "sex": 1}
    assert (
        [item.case_id for item in report.index.cases] == ["c1", "c2"]
        and report.index.cases[1].terms == ["L2", "L3"]
        and report.index.cases[1].genes == ["SYNGENE_B"]
    )
    dumped = repr(report.index.model_dump())
    for dropped in ("age", "sex", "excluded", "some narrative"):
        assert dropped not in dumped
    shuffled = rows[:]
    random.Random(7).shuffle(shuffled)
    assert build_index(shuffled, **kwargs).index.pin() == report.index.pin()


# ---------------------------------------------------------------- lookup


def test_five_synthetic_queries_match_the_stored_examples_in_content():
    stored = spec_example("5c_output.synthetic.json")["outputs"]
    mine = run_5c()
    assert [output["query_id"] for output in mine] == [item["query_id"] for item in stored] == ["Q-A", "Q-B", "Q-C", "Q-D", "Q-E"]
    for output, expected in zip(mine, stored):
        if output["query_id"] == "Q-E":
            # deliberate difference: fewer than four terms have no size stratum, so stratum and floor are null (the example prints 4-5 and its floor)
            assert output["stratum"] is None and output["floor"] is None and expected["stratum"] == "4-5"
            expected = dict(expected, stratum=None, floor=None)
        assert without_hashes(output) == without_hashes(expected), output["query_id"]
        assert verify_output_hash(output)


def test_output_hash_equals_the_example_hash_scheme_when_the_content_is_equal():
    stored = spec_example("5c_output.synthetic.json")["outputs"]
    for output, expected in zip(run_5c(), stored):
        if output["query_id"] == "Q-E":
            continue
        assert reference_hash(expected) == expected["output_hash"]  # the scheme is understood
        assert reference_hash(dict(output, pins=expected["pins"])) == expected["output_hash"], output["query_id"]


def test_masking_removes_and_counts_the_researchers_own_publication_and_the_known_bad_case_shows_it():
    index, ontology, ic_pin, queries = load_5c()
    raw = next(item for item in queries if item["query_id"] == "Q-A")
    query = S5cQuery(query_id="Q-A", hpo_present=raw["terms"], s01_1d_status="ANSWERED", own_publications=raw["own_publications"], corpus_pin=index.pin())
    masked = lookup(query, index, ontology, knowledge_asof=KNOWLEDGE_ASOF, ic_pin=ic_pin)
    unmasked = lookup(query, index, ontology, knowledge_asof=KNOWLEDGE_ASOF, ic_pin=ic_pin, masking=False)  # known bad: the masking rule is switched off
    own = set(raw["own_publications"])
    assert masked["masked_publications"] == sorted(own) and masked["n_masked_cases"] == 2
    assert not own & {row["source"]["id"] for row in masked["rows"]}
    assert own & {row["source"]["id"] for row in unmasked["rows"]}  # without masking the own source comes back, so the check above is not empty
    assert unmasked["masked_publications"] == [] and unmasked["n_masked_cases"] == 0


def test_rows_are_ranked_capped_at_ten_and_carry_the_short_list_statement_only_below_three():
    ontology = leaf_ontology()
    twelve = [case(f"c{i:02d}", f"p{i:02d}", ["L1", "L2", "L3", "L4"]) for i in range(1, 13)]
    out = run(ontology, small_corpus(ontology, twelve), ["L1", "L2", "L3", "L4"])
    assert (
        out["status"] == "ANSWERED" and len(out["rows"]) == 10 and [row["rank"] for row in out["rows"]] == list(range(1, 11)) and out["few_rows_note"] is None
    )
    assert [row["store_case_id"] for row in out["rows"]] == [f"c{i:02d}" for i in range(1, 11)]  # ties are broken by case id
    assert all(row["flags"] == ["identical_profile"] for row in out["rows"]) and out["stratum"] == "4-5" and out["floor"] == 1.0
    two = run(ontology, small_corpus(ontology, twelve[:2]), ["L1", "L2", "L3", "L4"])
    assert (
        len(two["rows"]) == 2
        and "Only 2 published cases passed" in two["few_rows_note"]
        and "does not show that no other similar case exists" in two["few_rows_note"]
    )
    three = run(ontology, small_corpus(ontology, twelve[:3]), ["L1", "L2", "L3", "L4"])
    assert three["few_rows_note"] is None


def test_no_case_above_floor_names_the_best_score_and_the_release():
    ontology = leaf_ontology()
    out = run(ontology, small_corpus(ontology, [case("c1", "p1", ["L5", "L6", "L7", "L8"])], floor=1.5), ["L1", "L2", "L3", "L4"])
    assert out["status"] == "ABSTAINED" and out["abstention"]["reason"] == "no_case_above_floor" and out["rows"] == [] and out["header"] is None
    assert out["abstention"]["statistic"] == {"best_score": 1.0, "floor": 1.5} and "SYN-C-1" in out["abstention"]["detail"]
    assert out["abstention"]["resolves_with"] == "extra_hpo_terms"


def test_corpus_pin_missing_when_no_pin_or_a_pin_of_another_corpus():
    ontology = leaf_ontology()
    corpus = small_corpus(ontology, [case("c1", "p1", ["L1", "L2", "L3", "L4"])])
    assert run(ontology, corpus, ["L1", "L2", "L3", "L4"], pinned=False)["abstention"]["reason"] == "corpus_pin_missing"
    other = Pin(resource_id="syn_corpus", release_id="SYN-C-1", released_at="2026-01-01", date_quality="release", sha256="sha256:" + "0" * 64)
    query = S5cQuery(query_id="Q-T", hpo_present=["L1", "L2", "L3", "L4"], s01_1d_status="ANSWERED", corpus_pin=other)
    out = lookup(query, corpus, ontology, knowledge_asof=KNOWLEDGE_ASOF, ic_pin=make_pin("syn_ic", "SYN-IC-1", "2026-01-01", ontology))
    assert out["abstention"]["reason"] == "corpus_pin_missing" and out["abstention"]["resolves_with"] == "pin_corpus" and out["rows"] == []
    assert len(out["pins"]) == 1  # only the information-content pin: no corpus was searched


def test_phenotype_nonspecific_for_three_terms_or_when_step_1_declined():
    ontology = leaf_ontology()
    corpus = small_corpus(ontology, [case("c1", "p1", ["L1", "L2", "L3", "L4"])])
    few = run(ontology, corpus, ["L1", "L2", "L3"])
    assert few["abstention"]["reason"] == "phenotype_nonspecific" and few["stratum"] is None and few["floor"] is None and few["n_terms"] == 3
    assert few["abstention"]["statistic"] == {"n_terms": 3.0, "min_terms": 4.0}
    declined = run(ontology, corpus, ["L1", "L2", "L3", "L4"], status="ABSTAINED")
    assert declined["abstention"]["reason"] == "phenotype_nonspecific" and declined["stratum"] == "4-5" and declined["rows"] == []


def test_unknown_terms_are_dropped_and_listed_and_known_terms_alone_decide_the_count():
    ontology = leaf_ontology()
    corpus = small_corpus(ontology, [case("c1", "p1", ["L1", "L2", "L3", "L4"])])
    out = run(ontology, corpus, ["L1", "L2", "L3", "L4", "ZZ:1", "ZZ:0"])
    assert out["dropped_terms"] == ["ZZ:0", "ZZ:1"] and out["n_terms"] == 4 and out["status"] == "ANSWERED"
    assert "dropped_terms" not in run(ontology, corpus, ["L1", "L2", "L3", "L4"])


def test_the_input_order_and_repeats_do_not_change_the_output():
    ontology = leaf_ontology()
    corpus = small_corpus(ontology, [case("c1", "p1", ["L1", "L2", "L3", "L4"]), case("c2", "p2", ["L1", "L2", "L5", "L6"])])
    first = run(ontology, corpus, ["L1", "L2", "L3", "L4"])
    again = run(ontology, corpus, ["L4", "L3", "L2", "L1", "L1"])
    assert first == again and first == run(ontology, corpus, ["L1", "L2", "L3", "L4"])


def test_egress_is_e0_link_outs_are_static_and_no_forbidden_key_exists():
    for output in run_5c():
        assert output["egress"] == {"level": "E0", "outbound_calls": 0}
        assert output["link_outs"] and all(
            item["kind"] == "static_landing" and item["params"] == [] and item["terms_read"] is False for item in output["link_outs"]
        )
        assert forbidden_key_paths(output) == [] and "diagnosis" not in repr(output)
        if output["status"] == "ANSWERED":
            assert output["header"].startswith("Published cases only") and "not a count of similar patients" in output["header"]
            assert all(row["source"]["id_type"] == "SYNTHETIC_PUB" and row["corpus_release"] == "SYN-0.0.1" for row in output["rows"])


def test_lookup_negative_rules_lk01_to_lk06():
    with refused("LK-01"):
        LinkOut(id="x1", label="X", kind="dynamic", params=[], terms_read=False)
    with refused("LK-01"):
        LinkOut(id="x1", label="X", kind="static_landing", params=["hpo"], terms_read=False)  # a prefilled link-out is refused
    with refused("LK-02"):
        LinkOut(id="bad id", label="X", kind="static_landing", params=[], terms_read=False)
    with refused("LK-03"):
        S5cQuery(query_id="has space", hpo_present=[], s01_1d_status="ANSWERED")
    with refused("LK-03"):
        S5cQuery(query_id="q1", hpo_present=["bad term"], s01_1d_status="ANSWERED")
    with refused("LK-04"):
        S5cQuery(query_id="q1", hpo_present=[], s01_1d_status="MAYBE")
    from genoarch_casebook.lookup import Egress

    with refused("LK-05"):
        Egress(level="E1", outbound_calls=0)
    with refused("LK-05"):
        Egress(level="E0", outbound_calls=1)
    ontology = leaf_ontology()
    corpus = small_corpus(ontology, [case("c1", "p1", ["L1", "L2", "L3", "L4"])])
    wrong = Pin(resource_id="syn_ic", release_id="SYN-IC-1", released_at="2026-01-01", date_quality="release", sha256="sha256:" + "0" * 64)
    query = S5cQuery(query_id="Q-T", hpo_present=["L1", "L2", "L3", "L4"], s01_1d_status="ANSWERED", corpus_pin=corpus.pin())
    with refused("LK-06"):
        lookup(query, corpus, ontology, knowledge_asof=KNOWLEDGE_ASOF, ic_pin=wrong)
    with pytest.raises(ValidationError):
        S5cQuery(query_id="q1", hpo_present=[], s01_1d_status="ANSWERED", age=4)  # a closed model: no field for a person's details


def test_default_texts_are_the_fixed_strings_of_the_example():
    assert "{release}" in DEFAULT_TEXTS.lookup_header and "{n}" in DEFAULT_TEXTS.few_rows and len(DEFAULT_TEXTS.link_outs) == 3
