"""Condition facts, panels and typed negative evidence (S09 section 4). Missing evidence is typed as missing, never as negative; AT4 fault injection."""

import pytest
from genoarch_target.negative import REGISTRY, evaluate_claims, has_flag
from genoarch_target.panels import constraint_panel, derive_facts, essentiality_panel, expression_panel, safety_flags, structure_panel, tractability_panel

from ._helpers import make_slice, make_target

TISSUE = "UBERON:9999991"


def claims(**kw):
    kw.setdefault("ot", make_slice())
    kw.setdefault("upstream", None)
    kw.setdefault("tissues", [TISSUE])
    kw.setdefault("considered", ["total_reduction", "allele_selective_reduction"])
    kw.setdefault("as_of", "2026-12-25")
    kw.setdefault("share_alike_panel", False)
    return evaluate_claims(**kw)


def by_claim(findings, name):
    return [f for f in findings if f["claim"] == name]


def upstream(**kw):
    return make_target(extra={"upstream": kw}).upstream


def test_facts_heterozygous_and_residual_protein_are_three_valued():
    het = derive_facts(make_target(zygosity="het").variants, None, None, 0.6)
    hom = derive_facts(make_target(zygosity="hom").variants, None, None, 0.6)
    unknown = derive_facts(make_target(zygosity="unknown").variants, None, None, 0.6)
    assert (het["heterozygous"], hom["heterozygous"], unknown["heterozygous"]) == (True, False, None)
    assert derive_facts(make_target("stop_gained").variants, None, None, 0.6)["residual_protein_or_premature_stop"] is True
    assert derive_facts(make_target("transcript_ablation").variants, None, None, 0.6)["residual_protein_or_premature_stop"] is False
    assert derive_facts(make_target("splice_donor_variant").variants, None, None, 0.6)["residual_protein_or_premature_stop"] is None
    assert derive_facts([], None, None, 0.6)["heterozygous"] is None


def test_no_splice_evidence_is_missing_evidence_not_a_negative():
    assert derive_facts(make_target(splice=False).variants, None, None, 0.6)["variant_alters_splicing_with_evidence"] is None
    assert derive_facts(make_target(splice=None).variants, None, None, 0.6)["variant_alters_splicing_with_evidence"] is None
    assert derive_facts(make_target(splice=True).variants, None, None, 0.6)["variant_alters_splicing_with_evidence"] is True


def test_the_two_9b_facts_are_left_to_9b_and_all_nine_facts_exist():
    facts = derive_facts(make_target().variants, make_slice(), None, 0.6)
    assert facts["delivery_feasible"] is None and facts["coding_sequence_fits_vector"] is None and len(facts) == 9 and list(facts) == sorted(facts)


@pytest.mark.parametrize(
    ("slice_kw", "expect"),
    [
        ({"lof_oe_upper": 0.31}, False),
        ({"lof_oe_upper": 0.74}, None),
        ({"lof_oe_upper": 0.74, "human_lof_disease_elsewhere": False}, True),
        ({"lof_oe_upper": 0.74, "is_essential": True}, False),
        ({"lof_oe_upper": 0.74, "human_lof_disease_elsewhere": True}, False),
        ({"lof_oe_upper": None, "is_essential": None}, None),
        ({"status": "error"}, None),
    ],
)
def test_partial_loss_tolerated_needs_all_three_parts(slice_kw, expect):
    ot = make_slice(**slice_kw)
    assert derive_facts(make_target().variants, ot, None, 0.6)["partial_loss_tolerated"] is expect


def test_constraint_panel_keeps_the_raw_value_and_the_cutoff_and_reports_missing_data():
    assert constraint_panel(make_slice(lof_oe_upper=0.31), 0.6) == {
        "lof_oe_upper": 0.31,
        "threshold": 0.6,
        "source": "Open Targets geneticConstraint (gnomAD)",
        "version": "OT 26.09",
    }
    missing = constraint_panel(make_slice(lof_oe_upper=None), 0.6)
    assert missing["lof_oe_upper"] is None and missing["status"] == "not_assessable"
    assert constraint_panel(None, 0.6)["version"] is None and essentiality_panel(None)["status"] == "not_assessable"
    assert essentiality_panel(make_slice(is_essential=False, chronos=-0.1))["chronos"] == -0.1


def test_expression_and_structure_panels_do_not_turn_missing_into_absent():
    ups = upstream(s06_expression=[{"uberon": TISSUE, "covered": False}, {"uberon": "UBERON:9999992", "covered": True, "median_tpm": 4.5}])
    assert expression_panel(ups, [TISSUE, "UBERON:9999992", "UBERON:9999993"]) == {
        TISSUE: {"covered": False, "median_tpm": None},
        "UBERON:9999992": {"median_tpm": 4.5},
        "UBERON:9999993": {"covered": None, "median_tpm": None},
    }
    assert structure_panel(None, None)["status"] == "not_assessable"
    assert structure_panel(upstream(s10_structure={"n_experimental": 0, "n_predicted": 1}), None)["n_experimental"] == 0
    assert structure_panel(None, make_slice(pdb_xrefs=2))["pdb_xrefs"] == 2


def test_tractability_scores_only_reduction_and_potentiation_and_never_says_intractable():
    rows = ["total_reduction", "potentiate_correct_readthrough", "allele_selective_reduction", "augment_or_replace", "redirect_splicing"]
    panel = {p["row"]: p for p in tractability_panel(rows, make_slice())}
    assert panel["total_reduction"]["status"] == "assessed" and "antibody" in panel["total_reduction"]["detail"]
    assert panel["potentiate_correct_readthrough"]["detail"].startswith("small molecule")
    for row in ("allele_selective_reduction", "augment_or_replace", "redirect_splicing"):
        assert panel[row]["status"] == "not_assessable" and "intractable" not in panel[row]["detail"]
    assert tractability_panel(["total_reduction"], None)[0]["status"] == "not_assessable"
    assert "partly unknown" in tractability_panel(["total_reduction"], make_slice(tractability={"small_molecule": False}))[0]["detail"]


def test_safety_flags_name_the_direction_they_apply_to():
    ot = make_slice(lof_oe_upper=0.31, is_essential=True, safety_liabilities=["x"], human_lof_disease_elsewhere=True, known_gof_disease_elsewhere=True)
    dec = safety_flags("decrease", ot, 0.6)
    assert {f["applies_to"] for f in dec} == {"decrease"} and len(dec) == 4
    assert [f["flag"] for f in safety_flags("increase", ot, 0.6)] == ["known GoF disease record"]
    assert (
        safety_flags("undetermined", ot, 0.6) == []
        and safety_flags("decrease", None, 0.6) == []
        and safety_flags("decrease", make_slice(status="error"), 0.6) == []
    )


def test_structure_claim_needs_an_answer_and_a_pin_before_it_is_absent():
    absent = by_claim(claims(upstream=upstream(s10_structure={"n_experimental": 0, "n_predicted": 1, "pin": "S10-PIN"}))[0], "no_experimental_structure")[0]
    assert absent["status"] == "CONFIRMED_ABSENT" and absent["scope"]["resources"] == [{"name": "S10 structure_resolve", "pin": "S10-PIN"}]
    unpinned = by_claim(claims(upstream=upstream(s10_structure={"n_experimental": 0}))[0], "no_experimental_structure")[0]
    assert unpinned["status"] == "NOT_ASSESSABLE"
    present = by_claim(claims(upstream=upstream(s10_structure={"n_experimental": 3, "pin": "P"}))[0], "no_experimental_structure")[0]
    assert present["status"] == "PRESENT"
    nothing = by_claim(claims()[0], "no_experimental_structure")[0]
    assert nothing["status"] == "NOT_ASSESSABLE" and nothing["scope"]["resources"] == []
    assert by_claim(claims(ot=make_slice(pdb_xrefs=2))[0], "no_experimental_structure")[0]["status"] == "PRESENT"


def test_expression_claim_never_calls_an_uncovered_tissue_absent():
    def status(entry):
        return by_claim(claims(upstream=upstream(s06_expression=[entry]))[0], "not_expressed_in_affected_tissue")[0]["status"]

    assert status({"uberon": TISSUE, "covered": False}) == "NOT_ASSESSABLE"
    assert status({"uberon": TISSUE, "covered": True, "median_tpm": None}) == "NOT_ASSESSABLE"
    assert status({"uberon": TISSUE, "covered": True, "median_tpm": 3.0, "source": "S06"}) == "PRESENT"
    assert status({"uberon": TISSUE, "covered": True, "median_tpm": 0.0, "source": "S06-PIN"}) == "CONFIRMED_ABSENT"
    assert status({"uberon": TISSUE, "covered": True, "median_tpm": 0.0}) == "NOT_ASSESSABLE"  # no pin
    assert by_claim(claims(tissues=[])[0], "not_expressed_in_affected_tissue")[0]["status"] == "NOT_ASSESSABLE"
    assert by_claim(claims()[0], "not_expressed_in_affected_tissue")[0]["status"] == "NOT_ASSESSABLE"  # no S06 entry for the tissue


def test_an_empty_safety_list_is_no_information_and_a_non_empty_one_is_present():
    empty = by_claim(claims()[0], "no_safety_data")[0]
    assert empty["status"] == "NOT_ASSESSABLE" and "not evidence of safety" in empty["note"]
    assert by_claim(claims(ot=make_slice(safety_liabilities=None))[0], "no_safety_data")[0]["status"] == "NOT_ASSESSABLE"
    assert by_claim(claims(ot=make_slice(safety_liabilities=["a"]))[0], "no_safety_data")[0]["status"] == "PRESENT"
    assert by_claim(claims(ot=None)[0], "no_safety_data")[0]["status"] == "NOT_ASSESSABLE"


def test_tractability_claim_statuses():
    def status(row="total_reduction", **kw):
        return [f for f in claims(**kw)[0] if f["claim"] == "no_tractability_for_modality" and f["affects"] == [row]][0]["status"]

    assert status() == "CONFIRMED_ABSENT"
    assert status(ot=make_slice(tractability={"antibody": True})) == "PRESENT"
    assert status(ot=make_slice(tractability_flags={"approved_drug": True})) == "CONFLICT"
    assert status(ot=make_slice(tractability=None)) == "NOT_ASSESSABLE"
    assert status(ot=make_slice(version="UNPINNED")) == "NOT_ASSESSABLE"
    assert status("allele_selective_reduction") == "NOT_ASSESSABLE"


@pytest.mark.parametrize("fault", [{"status": "error"}, {"status": "empty"}])
def test_at4_fault_injection_never_gives_confirmed_absent(fault):
    findings, _ = claims(ot=make_slice(**fault), upstream=upstream(s10_structure={"n_experimental": 0, "pin": "P"}), share_alike_panel=True)
    ot_claims = [f for f in findings if f["claim"] in ("no_tractability_for_modality", "no_safety_data", "no_mouse_phenotype_or_ortholog")]
    assert (
        ot_claims
        and {f["status"] for f in ot_claims} <= {"NOT_ASSESSED_ERROR", "NOT_ASSESSABLE"}
        and any(f["status"] == "NOT_ASSESSED_ERROR" for f in ot_claims)
    )
    assert all(f["status"] != "CONFIRMED_ABSENT" for f in findings if f["claim"] in ("no_tractability_for_modality", "no_safety_data"))


def test_at4_probe_versus_tractability_conflict_is_a_conflict_not_an_absence():
    ot = make_slice(chemical_probes=[], tractability_flags={"approved_drug": True})
    findings, panel = claims(ot=ot, share_alike_panel=True)
    assert [c["status"] for c in panel["claims"] if c["claim"] == "no_chemical_probe"] == ["CONFLICT"]
    assert all(f["status"] != "CONFIRMED_ABSENT" for f in findings if f["claim"] in ("no_chemical_probe", "no_tractability_for_modality"))


def test_class_c_claims_are_licence_gated_and_never_enter_the_verdict_list():
    off, panel_off = claims()
    assert panel_off is None
    assert {f["status"] for f in off if f["claim"] in ("no_chemical_probe", "no_clinical_precedent")} == {"NOT_ASSESSED_LICENCE"}
    on, panel_on = claims(ot=make_slice(chemical_probes=[], clinical_precedent=False), share_alike_panel=True)
    assert {f["status"] for f in on if f["claim"] in ("no_chemical_probe", "no_clinical_precedent")} == {
        "NOT_ASSESSED_LICENCE"
    }  # the verdict list never carries them
    assert panel_on["licence_class"] == "C" and panel_on["excluded_from_verdict"] is True
    assert {c["claim"]: c["status"] for c in panel_on["claims"]} == {"no_chemical_probe": "CONFIRMED_ABSENT", "no_clinical_precedent": "CONFIRMED_ABSENT"}
    assert {c["status"] for c in claims(ot=make_slice(status="error"), share_alike_panel=True)[1]["claims"]} == {"NOT_ASSESSED_ERROR"}
    assert {c["status"] for c in claims(ot=make_slice(chemical_probes=["p"], clinical_precedent=True), share_alike_panel=True)[1]["claims"]} == {"PRESENT"}
    assert {c["status"] for c in claims(ot=make_slice(), share_alike_panel=True)[1]["claims"]} == {"NOT_ASSESSABLE"}


def test_mouse_claim_cannot_be_confirmed_absent_because_the_ortholog_resource_is_not_queried():
    from genoarch_target.models import EvidenceRowIn

    assert by_claim(claims()[0], "no_mouse_phenotype_or_ortholog")[0]["status"] == "NOT_ASSESSABLE"
    present = make_slice(evidence_rows=[EvidenceRowIn(datasource="impc", species="mouse", asserted=["LoF"])])
    assert by_claim(claims(ot=present)[0], "no_mouse_phenotype_or_ortholog")[0]["status"] == "PRESENT"


def test_has_flag_reads_consequence_and_conflict_and_the_registry_is_complete():
    assert set(REGISTRY) == {
        "no_chemical_probe",
        "no_experimental_structure",
        "not_expressed_in_affected_tissue",
        "no_mouse_phenotype_or_ortholog",
        "no_clinical_precedent",
        "no_tractability_for_modality",
        "no_safety_data",
    }
    assert has_flag([{"claim": "no_safety_data", "status": "NOT_ASSESSABLE", "consequence": "flag"}])
    assert has_flag([{"claim": "x", "status": "CONFLICT", "consequence": "info"}])
    assert not has_flag([{"claim": "no_experimental_structure", "status": "PRESENT", "consequence": "info"}])
    assert has_flag([{"claim": "no_safety_data", "status": "PRESENT", "consequence": "flag"}])
