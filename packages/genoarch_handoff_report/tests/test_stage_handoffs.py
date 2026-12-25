"""S06 to S07, S05 to S07, S05 to S08, pins, next-evidence (AD01, AD03, AD06, AD07, AD23 and the S05 to S08 edge)."""

import copy

import pytest
from genoarch_handoff_report import (
    DEFAULT_PICKS,
    HandoffRefusal,
    S08Candidate,
    asof_args,
    candidates_for_s07,
    from_routing_candidate,
    licence_letter,
    mechanism_for_s07,
    pinref_to_report_pin,
    s07_pin_ids,
    s08_candidates_from_s05,
    s08_pin_to_pinref,
    to_pinref,
    to_routing_candidate,
    unify_next_evidence,
)
from genoarch_handoff_report.next_evidence import KINDS, S05_KINDS, S07_KINDS, to_s05_model
from genoarch_omics.models import Candidate as S07Candidate
from genoarch_reconcile.models_s05 import S05Output
from genoarch_routing.contract import Candidate as RoutingCandidate
from genoarch_routing.contract import S08Input
from genoarch_schema import PinRef
from handoff_helpers import example_input


def s05():
    return S05Output.model_validate(example_input()["s05_output"])


def test_mechanism_is_never_defaulted_to_loss_of_function_with_decay():
    assert mechanism_for_s07({"gene": "GENE_A"}) == "unknown"
    assert mechanism_for_s07({"gene": "GENE_A"}, "LoF") == "unknown"  # loss of function cannot be split into decay and other
    assert mechanism_for_s07({"gene": "GENE_A"}, "GoF") == "GoF_DN"
    assert mechanism_for_s07({"gene": "GENE_A", "mechanism": "splice"}) == "splice"
    assert mechanism_for_s07({"gene": "GENE_A"}, "something_new") == "unknown"
    with pytest.raises(HandoffRefusal):
        mechanism_for_s07({"gene": "GENE_A", "mechanism": "magic"})
    other = DEFAULT_PICKS.replace(s04_mechanism={"LoF": "LoF_NMD"})  # another owner decision changes the word
    assert mechanism_for_s07({"gene": "GENE_A"}, "LoF", other) == "LoF_NMD"


def test_s05_hypotheses_become_s07_candidates_with_the_rank_link_kept():
    output = s05()
    plan = candidates_for_s07(output.hypotheses, output.nota_mass, example_input()["s06_verdicts"], {"GENE_A": "GoF"})
    assert [c.id for c in plan.candidates] == ["h1", "h2", "h3"] and plan.hypothesis_ranks == {"h1": 1, "h2": 2, "h3": 3}
    assert plan.candidates[0].variant == "3-50000200-G-A" and plan.candidates[0].mechanism == "GoF_DN" and plan.candidates[1].mechanism == "unknown"
    assert plan.nota_prior == output.nota_mass and plan.left_out_ranks == ()
    assert isinstance(plan.candidates[0], S07Candidate)


def test_a_compound_model_keeps_the_extra_variant_and_a_missing_variant_is_left_out():
    raw = copy.deepcopy(example_input()["s05_output"])
    raw["hypotheses"][0]["variants"] = ["3-50000200-G-A", "3-50000900-T-C"]
    raw["hypotheses"][2]["variants"] = []
    plan = candidates_for_s07(S05Output.model_validate(raw).hypotheses, 0.1)
    assert plan.extra_variants == {"h1": ("3-50000900-T-C",)} and plan.left_out_ranks == (3,) and len(plan.candidates) == 2


def test_the_mitochondrial_key_cannot_enter_s07_today():
    raw = copy.deepcopy(example_input()["s05_output"])
    raw["hypotheses"][0]["variants"] = ["M-3243-A-G"]  # what the S05 pattern accepts
    with pytest.raises(HandoffRefusal) as caught:
        candidates_for_s07(S05Output.model_validate(raw).hypotheses, 0.1)
    assert caught.value.code == "HR-S07-VARIANT"  # VER13-013: the S07 label pattern refuses the MT key


def test_asof_rename_and_licence_letters():
    assert asof_args({"as_of": "2026-12-23", "x": 1}) == {"x": 1, "knowledge_asof": "2026-12-23"}
    assert asof_args({"as_of": None}) == {"knowledge_asof": None}
    assert asof_args({"as_of": "2026-12-23", "knowledge_asof": "2026-12-23"}) == {"knowledge_asof": "2026-12-23"}
    with pytest.raises(HandoffRefusal):
        asof_args({"as_of": "2026-12-23", "knowledge_asof": "2026-12-24"})
    assert [licence_letter(x) for x in ("A", "D", "U", "OPEN_CC0", "OPEN_SHAREALIKE", "ACADEMIC_ONLY")] == ["A", "D", "U", "A", "C", "D"]
    with pytest.raises(HandoffRefusal):
        licence_letter("E")


def test_pins_round_trip_and_fail_closed():
    row = example_input()["pin_rows"][0]
    pin = to_pinref(row)
    assert isinstance(pin, PinRef) and pin.pin_id == 41 and pin.resource_id == "hpo" and pin.version_label == "v2026-09-01" and pin.sha256 == row["digest"]
    register = example_input()["pin_register"]
    report_pin = pinref_to_report_pin(pin, register)
    assert report_pin.date_quality == "exact" and report_pin.licence_class == "B" and report_pin.published_at == "2026-09-01"
    for quality in ("exact", "approximate", "unknown", None):  # no PinRef word: refused, not coerced
        with pytest.raises(HandoffRefusal) as caught:
            to_pinref({**row, "date_quality": quality})
        assert caught.value.code == "HR-PIN-QUALITY"
    with pytest.raises(HandoffRefusal):
        pinref_to_report_pin(pin, {})  # no register row: licence class and retrieval date unknown
    observed = pinref_to_report_pin(to_pinref({**row, "date_quality": "observed"}), register)
    assert observed.date_quality == "observed"  # stays observed, so the report refuses it on purpose
    assert pinref_to_report_pin(pin, register, DEFAULT_PICKS.replace(release_pin_quality="approximate")).date_quality == "approximate"


def test_s08_pin_record_goes_through_the_shipped_conversion():
    raw = example_input()["s08_output"]["pins"][0]
    from genoarch_routing.contract import PinRecord

    pin = s08_pin_to_pinref(PinRecord.model_validate(raw))
    assert pin.pin_id == 41 and pin.published_at == "2026-09-01" and pin.date_quality == "release" and pin.sha256 is None


def test_s07_pin_strings_need_a_lookup():
    assert s07_pin_ids(["SYNTHETIC-byo-reference"], {"SYNTHETIC-byo-reference": 63}) == [63]
    for lookup in ({}, {"SYNTHETIC-byo-reference": True}, {"SYNTHETIC-byo-reference": "63"}):
        with pytest.raises(HandoffRefusal):
            s07_pin_ids(["SYNTHETIC-byo-reference"], lookup)


def test_next_evidence_has_one_shape_and_unknown_kinds_raise():
    assert KINDS == S05_KINDS + S07_KINDS + ("pin_corpus",)
    s05_item = {"kind": "parental_genotypes", "source": "S04", "target_ranks": [1], "detail": "d", "gain": 0.2}
    assert unify_next_evidence(s05_item, "S05") == s05_item
    s07_item = {"kind": "deeper_rna_coverage", "target_ranks": [1], "detail": "d", "power_model": 0.9, "eig_bits": 0.1}
    assert unify_next_evidence(s07_item, "S07") == {**s07_item, "source": "S07"}
    triple = unify_next_evidence({"evidence_type": "pin_corpus", "gene": "GENE_A", "expected_effect": "d"}, "SX3")
    assert triple["kind"] == "pin_corpus" and triple["source"] == "SX3" and triple["detail"] == "d"
    for bad in ({"kind": "invented_kind", "target_ranks": [], "detail": ""}, {"kind": "segregation", "source": "S99", "target_ranks": [], "detail": ""}):
        with pytest.raises(HandoffRefusal):
            unify_next_evidence(bad, "S05")


def test_the_reconcile_model_cannot_hold_the_widened_shape_yet():
    assert to_s05_model(unify_next_evidence({"kind": "segregation", "target_ranks": [1], "detail": "d"}, "S04")).kind == "segregation"
    with pytest.raises(HandoffRefusal) as caught:  # an S07 source and S07 extras: a PATCH_NOTES item for genoarch_reconcile
        to_s05_model(unify_next_evidence({"kind": "deeper_rna_coverage", "target_ranks": [1], "detail": "d", "power_model": 0.9}, "S07"))
    assert caught.value.code == "HR-NEXT-S05-MODEL"


def test_s05_to_s08_candidates_round_trip_and_hold_back_what_has_no_text():
    verdicts = example_input()["s06_verdicts"]
    candidates, left = s08_candidates_from_s05(s05().hypotheses, verdicts)
    assert [c.gene_symbol for c in candidates] == ["GENE_A", "GENE_B", "GENE_C"] and left == []
    assert candidates[0].variants == ("3-50000200-G-A",) and candidates[0].evidence_ids == (3001, 3002) and candidates[1].s06_verdict == "unassessable"
    built, held = to_routing_candidate(candidates[0])
    assert (
        isinstance(built, RoutingCandidate)
        and built.variants == ["3:g.50000200G>A"]
        and built.evidence_edge_ids == ["prov_event:3001", "prov_event:3002"]
        and held == []
    )
    assert from_routing_candidate(built, "GRCh38") == candidates[0]  # the round trip
    S08Input.model_validate(
        {
            "case_id": "case_synth0001",
            "spec_hash": "sha256:" + "0" * 64,
            "prior_run_id": "run_synth0001",
            "hpo_present": ["HP:0000001"],
            "candidates": [built.model_dump()],
        }
    )
    mito = S08Candidate(gene_symbol="MT-X", variants=("MT-3243-A-G", "7-100-AC-A"), evidence_ids=(1,), s06_verdict="plausible")
    shown, held = to_routing_candidate(mito)
    assert shown.variants == [] and [row["key"] for row in held] == ["MT-3243-A-G", "7-100-AC-A"]  # held back, never turned into text


def test_a_gene_without_an_s06_verdict_is_refused_and_a_gene_in_two_hypotheses_is_merged():
    with pytest.raises(HandoffRefusal) as caught:
        s08_candidates_from_s05(s05().hypotheses, example_input()["s06_verdicts"][:2])
    assert caught.value.code == "HR-S08-NO-S06"
    raw = copy.deepcopy(example_input()["s05_output"])
    raw["hypotheses"][1]["gene_symbol"] = "GENE_A"
    merged, _ = s08_candidates_from_s05(S05Output.model_validate(raw).hypotheses, example_input()["s06_verdicts"])
    assert (
        [c.gene_symbol for c in merged] == ["GENE_A", "GENE_C"]
        and merged[0].variants == ("3-50000200-G-A", "5-70000300-C-T")
        and merged[0].evidence_ids == (3001, 3002, 3003)
    )
