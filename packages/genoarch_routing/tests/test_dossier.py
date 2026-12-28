"""The novel-gene evidence inventory (S08 section 4.5, section 5 (ii); backlog task 11, the builder only)."""

from __future__ import annotations

from datetime import date

import pytest
from genoarch_routing import DOSSIER_LABEL, RoutingError, S08Input, build_dossier, is_retired, verify_hash
from genoarch_routing.contract import CATEGORIES, NovelGeneDossier
from genoarch_routing.dossier import GAP_FUNCTION, GAP_SECOND_PROBAND, GAP_SEGREGATION, counts_of, gaps_of, is_nominated, novelty_checks

from ._helpers import S08, load, load_clean

ITEM_1 = {
    "category": "case_level",
    "evidence_edge_id": "prov_event:2001",
    "pin_id": None,
    "note": "Rare variant in the proband that passes the S03 filters (placeholder).",
}
ITEM_2 = {
    "category": "context",
    "evidence_edge_id": "prov_event:2002",
    "pin_id": None,
    "note": "S06 verdict plausible: expressed in an affected tissue (placeholder).",
}


def candidates():
    return S08Input.model_validate(load_clean(S08, "example_r0.input.json")).model_dump()["candidates"]


def sources(clinvar_genes=()):
    return [
        {"resource": "hpo_genes_to_disease", "pin_id": 41, "genes_with_disease": ["OTHERG"]},
        {"resource": "clinvar", "pin_id": 52, "genes_with_disease": list(clinvar_genes)},
        {"resource": "gencc", "pin_id": 60, "genes_with_disease": []},
    ]


def r0(**changes):
    kwargs = dict(
        items_by_gene={"SYNTHG1": [ITEM_1, ITEM_2], "SYNTHG2": [{"category": "context", "evidence_edge_id": "prov_event:2003", "note": "placeholder"}]},
        novelty_sources=sources(),
        novel_at=date(2026, 10, 2),
        watch_id="watch_SYN_0001",
    )
    kwargs.update(changes)
    return build_dossier(candidates(), kwargs.pop("items_by_gene"), kwargs.pop("novelty_sources"), **kwargs)


def test_the_r0_dossier_equals_the_s08_example_except_for_the_other_nominated_field():
    out = r0()
    want = load(S08, "example_r0.output.json")["dossier"]
    dossier = dict(out["dossier"])
    assert dossier.pop("other_nominated") == []  # IMP29 addition: further nominated genes are listed, not dropped
    assert dossier == want
    assert out["status"] == "ANSWERED" and out["watch_id"] == "watch_SYN_0001" and out["exports"] == {} and verify_hash(out)
    assert NovelGeneDossier.model_validate(out["dossier"]).label == DOSSIER_LABEL


def test_the_label_says_informal_and_gives_no_points_or_tier():
    assert DOSSIER_LABEL == "Informal evidence inventory. Not a ClinGen classification. No points, no tier."
    text = str(r0()["dossier"]).lower()
    assert "points" not in text.replace("no points", "") and "tier" not in text.replace("no tier", "")


def test_all_seven_categories_are_counted_with_zeros():
    counts = r0()["dossier"]["counts"]
    assert list(counts) == list(CATEGORIES) and counts == {
        "case_level": 1,
        "segregation": 0,
        "case_control": 0,
        "function": 0,
        "functional_alteration": 0,
        "model_or_rescue": 0,
        "context": 1,
    }
    assert counts_of([]) == dict.fromkeys(CATEGORIES, 0)


def test_the_r1_dossier_retires_when_clinvar_now_links_the_gene_to_a_disease():
    out = r0(novelty_sources=sources(["SYNTHG1"]), novel_at=date(2026, 11, 6))
    want = load(S08, "example_r1.output.json")["dossier"]
    dossier = out["dossier"]
    assert [c["gene_absent"] for c in dossier["novelty_checks"]] == [True, False, True] == [c["gene_absent"] for c in want["novelty_checks"]]
    assert dossier["gaps"][0] == want["gaps"][0] == "Gene is no longer novel in ClinVar at the new pin: the case moves back to S05 reporting."
    assert is_retired(dossier) and not is_retired(r0()["dossier"])
    # The R1 example lists two gaps and the R0 example three for the same counts; this builder applies the R0 rule to both (spec conflict, see the README).
    assert dossier["gaps"][1:] == [GAP_SECOND_PROBAND, GAP_SEGREGATION, GAP_FUNCTION]


def test_no_candidate_with_a_case_level_item_gives_the_exact_abstention_of_the_spec():
    out = build_dossier(candidates(), {"SYNTHG1": [ITEM_2]}, sources(), novel_at=date(2026, 10, 2))
    want = load(S08, "example_abstained.output.json")["abstention"]
    assert out["status"] == "ABSTAINED" and out["dossier"] is None and out["exports"] == {}
    assert out["abstention"]["reason"] == "no_nominated_candidate" and out["abstention"]["detail"] == want["detail"]
    assert out["abstention"]["next_action"] == want["next_action"] and out["abstention"]["statistic"] == want["statistic"]
    assert verify_hash(out)


def test_a_candidate_whose_mechanism_verdict_is_implausible_is_not_nominated():
    cands = candidates()
    cands[0]["s06_verdict"] = "implausible"
    out = build_dossier(cands, {"SYNTHG1": [ITEM_1, ITEM_2]}, sources(), novel_at=date(2026, 10, 2))
    assert out["status"] == "ABSTAINED" and out["abstention"]["statistic"] == {"n_candidates": 2.0, "n_with_case_level_item": 1.0}
    assert (
        is_nominated({"s06_verdict": "plausible"}, [ITEM_1])
        and not is_nominated({"s06_verdict": "implausible"}, [ITEM_1])
        and not is_nominated({"s06_verdict": "plausible"}, [ITEM_2])
    )
    assert is_nominated({"s06_verdict": "unassessable"}, [ITEM_1]) and is_nominated({}, [ITEM_1])


def test_the_first_nominated_candidate_gets_the_dossier_and_the_others_are_listed():
    second = dict(ITEM_1, evidence_edge_id="prov_event:2003")
    out = r0(items_by_gene={"SYNTHG1": [ITEM_1], "SYNTHG2": [second]})
    assert out["dossier"]["gene_symbol"] == "SYNTHG1" and out["dossier"]["other_nominated"] == ["SYNTHG2"]


def test_gaps_follow_the_counts():
    base = dict.fromkeys(CATEGORIES, 0)
    assert gaps_of(base) == [GAP_SECOND_PROBAND, GAP_SEGREGATION, GAP_FUNCTION]
    assert gaps_of(dict(base, case_level=1)) == [GAP_SECOND_PROBAND, GAP_SEGREGATION, GAP_FUNCTION]
    assert gaps_of(dict(base, case_level=2)) == [GAP_SEGREGATION, GAP_FUNCTION]
    assert gaps_of(dict(base, case_level=2, segregation=1)) == [GAP_FUNCTION]
    assert gaps_of(dict(base, case_level=2, segregation=1, function=1)) == []
    assert gaps_of(dict(base, case_level=2, segregation=1, functional_alteration=1)) == []
    assert gaps_of(dict(base, case_level=2, segregation=1, model_or_rescue=3)) == [GAP_FUNCTION]  # a model alone is not a functional assay


def test_omim_is_never_consulted_for_novelty():
    for resource in ("omim", "OMIM", "omim_genemap"):
        with pytest.raises(RoutingError):
            novelty_checks("SYNTHG1", [{"resource": resource, "pin_id": 1, "genes_with_disease": []}])
    assert novelty_checks("G", [{"resource": "gencc", "pin_id": "60", "genes_with_disease": ["G"]}]) == [
        {"resource": "gencc", "pin_id": 60, "gene_absent": False}
    ]


@pytest.mark.parametrize(
    "item",
    [
        {"category": "pathway_story", "evidence_edge_id": "e1", "note": "x"},
        {"category": "context", "evidence_edge_id": "e1", "note": "see someone" + chr(64) + "example" + chr(46) + "org"},
        {"category": "context", "evidence_edge_id": "e1", "note": "Suggested dosing for it."},
    ],
)
def test_an_item_with_an_unknown_category_an_identifier_or_a_dose_is_refused(item):
    with pytest.raises(RoutingError):
        r0(items_by_gene={"SYNTHG1": [ITEM_1, item]})


def test_the_dossier_is_deterministic():
    assert r0() == r0()
