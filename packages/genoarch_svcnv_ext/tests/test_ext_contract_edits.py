"""Edits to the S03 to S06 contracts, as pure functions under D-S20-6 (S20-03)."""

import math

import pytest
from genoarch_svcnv_ext import (
    DEFAULT_SETTINGS,
    admits_variant_id,
    event_verdict,
    exclusion_reason,
    gate_suggested_evidence,
    read_resolves_with,
    relabel_hemizygous,
    s06_variant_entry,
    scan_object,
)
from genoarch_svcnv_ext.contract_edits import EVENT_ID_PATTERN, S04_LINE, S05_KIND

OFF = DEFAULT_SETTINGS.with_value("D-S20-6", "not_approved")
MODELS = {"ar_hom": [{"gene": "GENE_C", "variants": ["3-1130500-G-A"]}, {"gene": "GENE_Z", "variants": ["5-10-C-T"]}], "ar_comp_het": []}
HANDOFF = [{"event": "sv-3-1000000-1180000-DEL", "variant": "3-1130500-G-A", "gene": "GENE_C"}]


def test_sv_records_are_routed_not_out_of_domain_once_approved():
    assert exclusion_reason("sv")["excluded_as"] == "routed_to_S20" and exclusion_reason("cnv")["excluded_as"] == "routed_to_S20"
    assert exclusion_reason("sv", OFF)["excluded_as"] == "out_of_domain" and exclusion_reason("small")["excluded_as"] is None
    assert (
        exclusion_reason("sv")["default_assumed"][0]["decision"] == "D-S20-6"
        and exclusion_reason("sv", OFF)["default_assumed"][0]["label"] == "NON_DEFAULT_ASSUMED"
    )
    with pytest.raises(ValueError):
        exclusion_reason("repeat")


def test_ar_hom_inside_a_loss_becomes_comp_het_with_the_flag_and_the_input_is_not_changed():
    out = relabel_hemizygous(MODELS, HANDOFF)
    assert out["models"]["ar_hom"] == [{"gene": "GENE_Z", "variants": ["5-10-C-T"]}]
    assert out["models"]["ar_comp_het"] == [{"gene": "GENE_C", "variants": ["3-1130500-G-A", "sv-3-1000000-1180000-DEL"], "flags": ["hemizygous_in_deletion"]}]
    assert out["relabelled"] == [{"gene": "GENE_C", "variant": "3-1130500-G-A", "event": "sv-3-1000000-1180000-DEL"}]
    assert len(MODELS["ar_hom"]) == 2 and MODELS["ar_comp_het"] == []
    unmatched = relabel_hemizygous(MODELS, [{"event": "sv-3-1-2-DEL", "variant": "3-1130500-G-A", "gene": "OTHER"}])
    assert unmatched["relabelled"] == [] and len(unmatched["models"]["ar_hom"]) == 2  # a variant is moved only for its own gene


def test_not_approved_leaves_the_models_alone():
    out = relabel_hemizygous(MODELS, HANDOFF, OFF)
    assert out["relabelled"] == [] and out["models"]["ar_hom"] == MODELS["ar_hom"] and out["default_assumed"][0]["label"] == "NON_DEFAULT_ASSUMED"


def test_suggested_evidence_enters_only_after_acceptance_with_a_citation():
    items = [
        {"id": "s1", "event": "sv-3-1-2-DEL", "code": "PM3", "points": 50, "citation": "invented citation"},
        {"id": "s2", "event": "sv-3-1-2-DEL", "code": "5A", "points": 45, "citation": ""},
        {"id": "s3", "event": "sv-3-5-6-DUP", "code": "2E", "points": 0, "citation": "x"},
    ]
    out = gate_suggested_evidence(items, ["s1", "s2"])
    assert [e["from"] for e in out["user_evidence"]] == ["s1"] and out["pending"] == ["s2", "s3"] and out["s04_line"] == S04_LINE
    assert gate_suggested_evidence(items, ["s1"], OFF)["user_evidence"] == [] and gate_suggested_evidence(items, [])["user_evidence"] == []


def test_variant_id_pattern_admits_event_ids_only_when_approved():
    assert admits_variant_id("sv-3-1000000-1180000-DEL") and admits_variant_id("sv-MT-9000-12000-DEL") and admits_variant_id("3-1130500-G-A")
    assert not admits_variant_id("sv-3-1000000-1180000-DEL", OFF) and admits_variant_id("3-1130500-G-A", OFF)
    for bad in ("sv-3-1-DEL", "sv-3-x-2-DEL", "SV-3-1-2-DEL", "sv-3-1-2-del", "", "3-1130500-G"):
        assert not admits_variant_id(bad) and not (EVENT_ID_PATTERN.match(bad) and bad.startswith("sv-") is False)


def test_s20_resolves_with_is_read_as_the_s05_kind():
    item = {"token": "long_read_analysis", "action": "long-read or optical mapping"}
    assert read_resolves_with(item)["kind"] == S05_KIND == "rna_or_sv_analysis" and read_resolves_with(item, OFF) is None


def test_s06_entry_gains_class_and_genes_and_the_event_verdict_is_best_llr_minus_ln_k():
    assert s06_variant_entry("sv-3-1-2-DEL", "cnv_bed", ["GENE_B", "GENE_A"])["class"] == "CNV"
    assert s06_variant_entry("sv-3-1-2-INV", "sv_vcf", ["GENE_A"])["genes"] == ["GENE_A"] and s06_variant_entry("x", "repeat", [])["class"] == "REPEAT"
    old = s06_variant_entry("sv-3-1-2-DEL", "cnv_bed", ["GENE_A"], OFF)
    assert "class" not in old and "genes" not in old
    with pytest.raises(ValueError):
        s06_variant_entry("x", "bam", [])
    verdict = event_verdict({"GENE_A": 2.0, "GENE_B": 3.5}, 4)
    assert verdict["best_gene"] == "GENE_B" and verdict["score"] == round(3.5 - math.log(4), 6)
    assert event_verdict({"GENE_A": 1.0}, 1)["score"] == 1.0
    for k in (0, -2, True, 2.5):
        assert event_verdict({"GENE_A": 1.0}, k)["score"] is None
    assert event_verdict({}, 3)["score"] is None and scan_object(verdict) == []
