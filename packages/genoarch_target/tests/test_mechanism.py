"""Mechanism-class inference (S09 section 4 and 5): the bound, tier precedence without voting, consistency, calibration and abstention."""

import pytest
from genoarch_target.evidence import UnknownDatasource, dosage_entry, normalise_row, pvs1_applied, pvs1_entry
from genoarch_target.mechanism import consequence_class, infer_mechanism, variant_bound
from genoarch_target.models import EvidenceRowIn, Tier3Input, Variant


def var(consequence="missense_variant", *, nmd="not_applicable", vid="V1", codes=None, zyg="het"):
    raw = {"id": vid, "consequence": consequence, "nmd": nmd, "zygosity": zyg}
    if codes:
        raw["acmg"] = {"class": "LP", "codes": codes}
    return Variant.model_validate(raw)


def row(datasource, asserted, **kw):
    return EvidenceRowIn(datasource=datasource, asserted=asserted, **kw)


def infer(variants, rows=(), **kw):
    kw.setdefault("alpha", 0.1)
    return infer_mechanism(variants, "AD", list(rows), **kw)


@pytest.mark.parametrize(
    ("consequence", "kind"),
    [
        ("stop_gained", "truncating"),
        ("frameshift_variant", "truncating"),
        ("transcript_ablation", "whole_gene"),
        ("splice_donor_variant", "splice"),
        ("inframe_deletion", "inframe"),
        ("missense_variant", "missense"),
        ("intron_variant", "other"),
        ("synonymous_variant", "other"),
    ],
)
def test_consequence_classes(consequence, kind):
    assert consequence_class(consequence) == kind


def test_bound_narrows_only_for_nmd_predicted_truncation_and_whole_gene_deletion():
    assert variant_bound([var("stop_gained", nmd="predicted")])[0] == {"LoF"}
    assert variant_bound([var("transcript_ablation", nmd="unknown")])[0] == {"LoF"}
    assert variant_bound([var("stop_gained", nmd="escape")])[0] == {"LoF", "GoF", "DN"}
    for kind in ("inframe_insertion", "splice_acceptor_variant", "missense_variant"):
        assert variant_bound([var(kind)])[0] == {"LoF", "GoF", "DN"}
    bound, notes, out = variant_bound([var("frameshift_variant", nmd="unknown")])
    assert bound == {"LoF", "GoF", "DN"} and not out and "NMD status unknown" in notes[0]  # unknown is not "predicted": the set is not narrowed
    assert variant_bound([])[0] == {"LoF", "GoF", "DN"}


def test_the_bound_of_several_variants_is_their_union_and_one_out_of_domain_variant_stops_the_step():
    bound, _, out = variant_bound([var("stop_gained", nmd="predicted"), var("missense_variant", vid="V2")])
    assert bound == {"LoF", "GoF", "DN"} and not out
    assert variant_bound([var("missense_variant"), var("intron_variant", vid="V2")])[2] is True
    res = infer([var("intron_variant")], [row("gene2phenotype", ["LoF"])])
    assert res.code == "OUT_OF_DOMAIN_VARIANT_CLASS" and res.mech_set == [] and res.guarantee == "none"


def test_tier_two_curated_row_decides_and_assumed_rows_stay_for_audit_only():
    rows = [row("gene2phenotype", ["GoF"]), row("impc", ["LoF"], species="mouse"), row("clinvar", ["LoF"])]
    res = infer([var()], rows)
    assert res.mech_set == ["GoF"] and res.tier == 2 and res.code is None and res.guarantee == "curated_assertion"
    used = {e["source"].split(" ")[0]: e["used"] for e in res.evidence}
    assert used == {"gene2phenotype": True, "impc": False, "clinvar": False}


def test_no_majority_vote_27_assumed_lof_rows_do_not_outvote_one_curated_gof_row():
    rows = [row("impc", ["LoF"], species="mouse") for _ in range(24)] + [row("clinvar", ["LoF"]) for _ in range(3)] + [row("orphanet", ["GoF"])]
    res = infer([var()], rows)
    assert res.mech_set == ["GoF"] and sum(e["used"] for e in res.evidence) == 1


def test_a_curated_row_with_no_direction_adds_nothing_and_is_not_used():
    res = infer([var()], [row("gene2phenotype", [])])
    assert res.code == "MECHANISM_UNKNOWN" and res.evidence[0]["used"] is False


def test_conflicting_curated_sources_take_the_union_and_opposite_directions_abstain():
    res = infer([var()], [row("gene2phenotype", ["LoF"]), row("orphanet", ["GoF"])])
    assert res.mech_set == ["LoF", "GoF"] and res.code == "MECHANISM_CONFLICT"
    res = infer([var()], [row("gene2phenotype", ["GoF"]), row("orphanet", ["DN"])])
    assert res.mech_set == ["GoF", "DN"] and res.code is None  # one direction: the table decides


def test_an_assertion_outside_its_scope_widens_to_the_bound_and_fails_the_compatibility_check():
    res = infer([var("missense_variant")], [row("gene2phenotype", ["LoF"], scope_consequences=["stop_gained"])])
    assert res.mech_set == ["LoF", "GoF", "DN"] and res.code == "MECHANISM_CONFLICT"
    assert {"check": "case variant class compatible with the assertion", "ok": False} in res.consistency
    inside = infer([var("stop_gained", nmd="escape")], [row("gene2phenotype", ["LoF"], scope_consequences=["stop_gained"])])
    assert inside.mech_set == ["LoF"] and {"check": "case variant class compatible with the assertion", "ok": True} in inside.consistency


def test_the_set_is_intersected_with_the_variant_bound_and_an_empty_intersection_abstains():
    res = infer([var("stop_gained", nmd="predicted")], [row("gene2phenotype", ["GoF"])])
    assert res.mech_set == [] and res.code == "MECHANISM_INCONSISTENT_WITH_S04"
    res = infer([var("stop_gained", nmd="predicted")], [row("gene2phenotype", ["LoF", "GoF"])])
    assert res.mech_set == ["LoF"] and res.code is None


def test_pvs1_at_strong_or_above_is_tier_one_and_requires_lof():
    strong = [{"code": "PVS1", "strength": "Strong"}, {"code": "PM2", "strength": "Supporting"}]
    res = infer([var(codes=strong)], [row("gene2phenotype", ["GoF"])])  # tier 1 decides: {LoF}; the curated GoF row is not consulted
    assert res.tier == 1 and res.mech_set == ["LoF"] and res.code is None
    assert pvs1_entry([var(codes=[{"code": "PVS1", "strength": "Very Strong"}])]) is not None
    assert pvs1_entry([var(codes=[{"code": "PVS1", "strength": "Moderate"}])]) is None


def test_pvs1_applied_at_any_strength_needs_lof_in_the_set_or_the_step_abstains():
    weak = [{"code": "PVS1", "strength": "Supporting"}]
    assert pvs1_applied([var(codes=weak)])
    res = infer([var(codes=weak)], [row("gene2phenotype", ["GoF"])])
    assert res.code == "MECHANISM_INCONSISTENT_WITH_S04"
    assert {"check": "S04 PVS1 not applied, or set includes LoF", "ok": False} in res.consistency


def test_variant_functional_result_is_tier_one_only_for_the_case_variant():
    mine = infer([var(vid="V1")], [row("case_functional", ["GoF"], variant_id="V1"), row("gene2phenotype", ["LoF"])])
    assert mine.tier == 1 and mine.mech_set == ["GoF"]
    other = infer([var(vid="V1")], [row("case_functional", ["GoF"], variant_id="V9"), row("gene2phenotype", ["LoF"])])
    assert other.tier == 2 and other.mech_set == ["LoF"] and other.evidence[0]["used"] is False


def test_clingen_hi_three_is_a_tier_two_loF_row_and_other_scores_are_not():
    assert dosage_entry(3, "PIN", "2026-01-01")["asserted"] == ["LoF"]
    assert all(dosage_entry(s, "PIN", None) is None for s in (None, 0, 1, 2, 30, 40, -1))
    res = infer([var()], hi_score=3, dosage_pin="PIN")
    assert res.mech_set == ["LoF"] and res.tier == 2 and res.evidence[0]["pin"] == "PIN"


def test_unknown_datasource_and_class_c_rows():
    with pytest.raises(UnknownDatasource):
        normalise_row(EvidenceRowIn(datasource="mystery", asserted=["LoF"]), [])
    entry = normalise_row(row("chembl", ["LoF"]), [])
    assert entry["level"] == "drug_precedent" and entry["used"] is False
    assert infer([var()], [row("chembl", ["LoF"])]).code == "MECHANISM_UNKNOWN"


def test_no_evidence_is_unknown_not_a_default_class():
    res = infer([var()])
    assert res.code == "MECHANISM_UNKNOWN" and res.mech_set == [] and res.tier is None and res.guarantee == "none"
    assert res.stratum.startswith("no_evidence")


def test_novel_gene_stratum_masks_tier_one_and_two_but_keeps_them_for_audit():
    rows = [row("gene2phenotype", ["LoF"])]
    assert infer([var()], rows).mech_set == ["LoF"]
    masked = infer([var()], rows, novel_gene=True)
    assert masked.code == "MECHANISM_UNKNOWN" and masked.evidence[0]["used"] is False
    t3 = Tier3Input(p_hat={"LoF": 0.9, "GoF": 0.05, "DN": 0.05}, n_cal={"LoF": 50, "GoF": 50, "DN": 50}, q_hat={"LoF": 0.3, "GoF": 0.3, "DN": 0.3})
    assert infer([var()], rows, novel_gene=True, tier3=t3).tier == 3


def test_tier_three_is_calibrated_and_conflicts_abstain_with_the_ledger_fields():
    t3 = Tier3Input(p_hat={"LoF": 0.55, "GoF": 0.40, "DN": 0.05}, n_cal={"LoF": 212, "GoF": 61, "DN": 48}, q_hat={"LoF": 0.62, "GoF": 0.78, "DN": 0.81})
    res = infer([var()], tier3=t3)
    assert res.tier == 3 and res.mech_set == ["LoF", "GoF"] and res.code == "MECHANISM_CONFLICT" and res.guarantee == "class_conditional"
    assert res.n_cal == {"LoF": 212, "GoF": 61, "DN": 48} and res.alpha_spent == 0.1
    single = Tier3Input(p_hat={"LoF": 0.9, "GoF": 0.05, "DN": 0.05}, n_cal=t3.n_cal, q_hat={"LoF": 0.3, "GoF": 0.3, "DN": 0.3})
    assert infer([var()], tier3=single).mech_set == ["LoF"]


def test_a_class_below_the_calibration_minimum_is_always_included_and_names_the_cause():
    t3 = Tier3Input(p_hat={"LoF": 0.05, "GoF": 0.9, "DN": 0.05}, n_cal={"LoF": 5, "GoF": 100, "DN": 100}, q_hat={"LoF": 0.1, "GoF": 0.3, "DN": 0.3})
    res = infer([var()], tier3=t3)  # LoF has 5 genes (below 9 at alpha 0.10): its threshold is infinite, so it is included next to GoF
    assert res.mech_set == ["LoF", "GoF"] and res.code == "CALIBRATION_TOO_SMALL" and res.q_hat["LoF"] is None
    narrow = Tier3Input(p_hat={"LoF": 0.05, "GoF": 0.9, "DN": 0.05}, n_cal={"LoF": 100, "GoF": 100, "DN": 100}, q_hat={"LoF": 0.1, "GoF": 0.3, "DN": 0.3})
    assert infer([var()], tier3=narrow).mech_set == ["GoF"]


def test_an_empty_learned_set_is_unknown_and_tier_three_keeps_pvs1_consistency():
    t3 = Tier3Input(p_hat={"LoF": 0.1, "GoF": 0.1, "DN": 0.1}, n_cal={"LoF": 50, "GoF": 50, "DN": 50}, q_hat={"LoF": 0.2, "GoF": 0.2, "DN": 0.2})
    assert infer([var()], tier3=t3).code == "MECHANISM_UNKNOWN"
    gof = Tier3Input(p_hat={"LoF": 0.05, "GoF": 0.9, "DN": 0.05}, n_cal={"LoF": 50, "GoF": 50, "DN": 50}, q_hat={"LoF": 0.2, "GoF": 0.2, "DN": 0.2})
    res = infer([var(codes=[{"code": "PVS1", "strength": "Supporting"}])], tier3=gof)
    assert res.code == "MECHANISM_INCONSISTENT_WITH_S04"


def test_tier_three_inputs_are_checked():
    with pytest.raises(ValueError):
        Tier3Input(p_hat={"LoF": 0.5, "GoF": 0.5}, n_cal={"LoF": 1, "GoF": 1, "DN": 1}, q_hat={"LoF": 0.1, "GoF": 0.1, "DN": 0.1})
    with pytest.raises(ValueError):
        Tier3Input(p_hat={"LoF": 1.5, "GoF": 0.0, "DN": 0.0}, n_cal={"LoF": 1, "GoF": 1, "DN": 1}, q_hat={"LoF": 0.1, "GoF": 0.1, "DN": 0.1})
