"""S05 reconcile: candidates and merge, feature table, scores and posterior, modes, gate and its fail-closed paths, next evidence, carry-forward."""
import copy

import pytest
from _util import certificate, example, resources, s05_input, spec_output
from genoarch_reconcile import S05Resources, reconcile
from genoarch_reconcile._base import dump
from genoarch_reconcile.models_s05 import GeneDiseaseLink
from genoarch_schema import Abstention


def out_of(result):
    return dump(result.output)


def case(**changes):
    doc = copy.deepcopy(example("s05_abstained.input.json"))
    doc.update(changes)
    return s05_input_from(doc)


def s05_input_from(doc):
    from genoarch_reconcile import S05Input

    return S05Input(**doc)


def test_structure_follows_the_spec_examples_field_by_field_except_the_invented_numbers():
    for name, spec in (("s05_answered.input.json", "example_answered.output.json"), ("s05_abstained.input.json", "example_abstained.output.json")):
        got, want = out_of(reconcile(s05_input(name), resources(), certificate())), spec_output(spec)
        for key in ("mode", "temperature", "carry_forward", "next_evidence", "risk_ledger", "graph_edges", "knowledge_asof", "research_use_only"):
            assert got[key] == want[key], key
        assert got["gate"]["answered"] == want["gate"]["answered"] and got["gate"]["withheld_because"] == want["gate"]["withheld_because"]
        assert got["gate"]["threshold"] == want["gate"]["threshold"] and got["gate"]["calibration_id"] == want["gate"]["calibration_id"]
        for a, b in zip(got["hypotheses"], want["hypotheses"]):
            for key in ("rank", "disease_id", "source_ids", "gene_symbol", "variants", "evidence_ids"):
                assert a[key] == b[key], (name, key)


def test_posterior_is_softmax_of_the_two_log_lr_parts_over_temperature_with_nota_at_zero():
    import math

    res = reconcile(s05_input("s05_answered.input.json"), resources(), certificate())
    out = res.output
    z = [math.exp((h.log_lr_phenotype + h.log_lr_genotype) / out.temperature) for h in out.hypotheses] + [1.0]
    expected = [v / sum(z) for v in z]
    got = [h.posterior for h in out.hypotheses] + [out.nota_mass]
    assert got == pytest.approx(expected, abs=2e-4) and sum(got) == pytest.approx(1.0, abs=5e-4)
    assert [h.rank for h in out.hypotheses] == [1, 2]


def test_openmim_and_orphanet_rows_merge_through_the_crosswalk_and_posteriors_add():
    res = reconcile(s05_input("s05_answered.input.json"), resources(), certificate())
    top = res.features[0]
    assert (top.disease_id, top.source_ids, top.step1_posterior, top.step1_rank) == ("MONDO:0007947", ["OMIM:154700", "ORPHA:558"], pytest.approx(0.46), 1)


def test_unmerged_duplicates_are_kept_separate_and_flagged_ambiguous_mapping():
    res = reconcile(s05_input("s05_answered.input.json"), S05Resources(pins=resources().pins), certificate())
    rows = {f.disease_id: f for f in res.features}
    assert {"OMIM:154700", "ORPHA:558"} <= set(rows) and rows["OMIM:154700"].flags == ["ambiguous_mapping"] and rows["ORPHA:558"].flags == ["ambiguous_mapping"]
    assert "ambiguous_mapping" not in rows["SYNTH:0002"].flags


def test_a_variant_gene_disease_outside_step1s_list_still_becomes_a_hypothesis_with_the_absent_floor():
    res = reconcile(s05_input("worked_case.input.json"), resources(), certificate())
    assert {f.disease_id for f in res.features} == {"SYNTH:0101", "SYNTH:0102", "SYNTH:0103"}
    extra = dict(example("worked_case.input.json"))
    extra["phenotype"] = {**extra["phenotype"], "diseases": extra["phenotype"]["diseases"][:2]}
    res = reconcile(s05_input_from(extra), S05Resources(**{**example("s05_resources.synthetic.json"), "gene_disease": [
        *example("s05_resources.synthetic.json")["gene_disease"], {"gene": "SYNTHG102", "disease_id": "SYNTH:0999", "gencc_tier": None}]}), certificate())
    row = next(f for f in res.features if f.disease_id == "SYNTH:0999")
    assert row.step1_posterior is None and row.step1_rank is None and row.gene_symbol == "SYNTHG102"


def test_feature_table_holds_the_spec_features_and_missing_values_are_none_not_zero():
    res = reconcile(s05_input("worked_case.input.json"), resources(), certificate())
    by = {f.disease_id: f for f in res.features}
    a, b, c = by["SYNTH:0101"], by["SYNTH:0102"], by["SYNTH:0103"]
    assert (a.p_best_variant, a.p_best_basis, a.tiers, a.clinvar_stars_max, a.moi, a.flags) == (0.9, "p_bayes", ["LP"], 2, ["AR"], ["SECOND_ALLELE_NOT_SEEN"])
    assert b.freq_states == ["UNRESOLVED_ANCESTRY"] and b.clinvar_stars_max is None
    assert (c.p_best_variant, c.gene_symbol, c.n_variants, c.tiers, c.moi) == (None, None, 0, [], [])
    assert res.context.candidate_count == 3 and res.context.n_unresolved_ancestry == 1 and res.context.open_world_p == 0.01


def test_tier_none_variant_contributes_p_bayes_only_and_calibrated_p_is_used_otherwise():
    doc = example("s05_answered.input.json")
    doc["variants"][0] = {**doc["variants"][0], "p_calibrated": 0.5}
    with_tier = reconcile(s05_input_from(doc), resources(), certificate())
    assert with_tier.features[0].p_best_variant == 0.5 and with_tier.features[0].p_best_basis == "p_calibrated"
    doc["variants"][0] = {**doc["variants"][0], "tier": None}
    withheld = reconcile(s05_input_from(doc), resources(), certificate())
    assert withheld.features[0].p_best_variant == 0.93 and withheld.features[0].p_best_basis == "p_bayes"


def test_recessive_gene_uses_the_weaker_of_the_two_best_alleles():
    doc = example("s05_answered.input.json")
    doc["gene_moi"]["FBN1"] = ["AR"]
    doc["variants"].append({**doc["variants"][0], "id": "15-1000500-A-G", "p_bayes": 0.6})
    doc["models"] = {}
    res = reconcile(s05_input_from(doc), resources(), certificate())
    top = res.features[0]
    assert top.p_best_variant == 0.93 and top.p_second_variant == 0.6 and "SECOND_ALLELE_NOT_SEEN" not in top.flags
    import math
    assert res.output.hypotheses[0].log_lr_genotype == pytest.approx(math.log(0.6 / 0.4), abs=1e-3)


def test_s03_model_restricts_the_variants_of_a_gene_and_an_unknown_moi_is_flagged():
    doc = example("s05_answered.input.json")
    doc["variants"].append({**doc["variants"][0], "id": "15-1000500-A-G", "p_bayes": 0.2})
    doc["gene_moi"] = {}
    res = reconcile(s05_input_from(doc), resources(), certificate())
    assert res.features[0].variants == ["15-1000100-C-T"] and res.features[0].model_group == "ad_inherited" and "MOI_UNKNOWN" in res.features[0].flags


# ------------------------------------------------------------------------------------------------------------------------------- modes
def test_no_vcf_is_phenotype_only_and_the_flag_asks_for_one():
    res = reconcile(case(variants=None), resources(), certificate())
    assert res.output.mode == "phenotype_only" and "NO_VCF_ASK_FOR_ONE" in res.flags
    assert all(h.log_lr_genotype == 0.0 for h in res.output.hypotheses)


def test_vcf_with_nothing_retained_is_phenotype_only_and_offers_sv_rna_and_reanalysis():
    res = reconcile(case(variants=[]), resources(), certificate(tau=[*certificate().model_dump()["tau"]]))
    assert res.output.mode == "phenotype_only" and not res.output.gate.answered
    assert {n.kind for n in res.output.next_evidence} >= {"rna_or_sv_analysis", "reanalysis_later"}
    assert all(h.log_lr_genotype == pytest.approx(-2.9957, abs=1e-4) for h in res.output.hypotheses)  # ln(1/20), the LIRICAL constant of S05 section 4


def test_step1_abstention_does_not_suppress_a_genotype_led_result():
    doc = example("s05_abstained.input.json")
    doc["phenotype"] = {**doc["phenotype"], "verdict": "abstain"}
    res = reconcile(s05_input_from(doc), resources(), certificate())
    assert res.output.mode == "genotype_led" and "PHENOTYPE_ABSTAINED_UPSTREAM" in res.flags
    assert all(h.log_lr_phenotype == 0.0 for h in res.output.hypotheses) and res.output.gate.threshold == 0.85
    assert "prov_event:1042" not in res.output.hypotheses[0].evidence_ids
    assert "extra_hpo_terms" not in {n.kind for n in res.output.next_evidence}


def test_both_inputs_absent_or_abstained_gives_upstream_abstained_with_an_empty_list():
    doc = example("s05_abstained.input.json")
    doc["phenotype"] = {**doc["phenotype"], "verdict": "abstain"}
    doc["variants"] = None
    res = reconcile(s05_input_from(doc), resources(), certificate())
    assert res.output.hypotheses == [] and res.output.carry_forward == [] and res.abstention["reason"] == "upstream_abstained"
    assert res.output.gate.answered is False and res.output.nota_mass == 1.0
    none_at_all = reconcile(case(phenotype=None, variants=None), resources(), certificate())
    assert none_at_all.abstention["reason"] == "upstream_abstained" and none_at_all.output.risk_ledger["alpha_spent"] == 0.0


# ------------------------------------------------------------------------------------------------------------------------------- the gate
def test_answered_example_answers_and_carries_only_the_answered_hypothesis():
    res = reconcile(s05_input("s05_answered.input.json"), resources(), certificate())
    g = res.output.gate
    assert g.answered and g.withheld_because is None and g.threshold == 0.78 and g.confidence >= g.threshold
    assert res.output.carry_forward == [1] and res.abstention is None and res.message is None and res.output.next_evidence == []
    assert res.output.risk_ledger == {"stage": "S05", "alpha_spent": 0.1, "guarantee": "marginal", "stratum": "SYNTH-stratum", "n_cal": 500}
    assert [e["type"] for e in res.output.graph_edges] == ["variant_in_gene", "hypothesis_support"]


def test_abstained_example_withholds_with_the_exact_template_and_the_ranked_list():
    res = reconcile(s05_input("s05_abstained.input.json"), resources(), certificate())
    g = res.output.gate
    assert not g.answered and g.withheld_because == "below_threshold" and len(res.output.hypotheses) == 2
    assert res.message.startswith("No single diagnosis can be named at your error budget. The leading hypothesis, FBN1 (disease name from the input: "
                                  "\"Marfan syndrome\"), has a model-estimated probability of ")  # the name is quoted data since VER21-011
    assert (" needed to answer at a 0.10 error budget. The ranked list below is for hypothesis generation only. This is a research-use-only result, "
            "not a diagnosis or clinical advice. Evidence that could separate the candidates: parental genotypes, extra HPO terms.") in res.message
    assert res.output.carry_forward == [1, 2] and res.output.risk_ledger["alpha_spent"] == 0.0
    assert g.margin == pytest.approx(res.output.hypotheses[0].posterior - res.output.hypotheses[1].posterior, abs=2e-4)


def test_abstention_envelope_is_a_valid_schema_abstention_with_the_a10_reason():
    res = reconcile(s05_input("s05_abstained.input.json"), resources(), certificate())
    ab = Abstention(**res.abstention)
    assert ab.reason.value == "below_threshold" and ab.code == "below_threshold" and set(ab.statistic) == {"confidence", "margin", "threshold"}
    assert [r.action for r in ab.resolves_with] == ["parental_genotypes", "extra_hpo_terms"]


@pytest.mark.parametrize(("change", "fragment"), [
    ({"pins": {"hpo_release": "v2025-01-01", "gencc_download": "SYNTH-2026-12-01", "mondo_release": "SYNTH-2026-11-01"}}, "resource pins differ"),
    ({"training_cutoff": "2026-12-24"}, "dated after"), ({"training_cutoff": "2025-01-01"}, "older than the oldest"),
    ({"tau": []}, "no threshold"),
])
def test_a_certificate_that_does_not_fit_the_run_fails_closed_as_calibration_void(change, fragment):
    cert = certificate(**change)
    pins = cert.pins if "pins" not in change else example("s05_certificate.synthetic.json")["pins"]
    res = reconcile(s05_input("s05_answered.input.json"), S05Resources(**{**example("s05_resources.synthetic.json"), "pins": pins}), cert)
    g = res.output.gate
    assert not g.answered and g.withheld_because == "calibration_void" and g.threshold is None
    assert Abstention(**res.abstention).reason.value == "input_out_of_domain" and fragment in res.abstention["detail"]
    assert res.output.risk_ledger["guarantee"] == "none" and len(res.output.hypotheses) == 2 and res.output.next_evidence == []


def test_no_certificate_means_no_answer_whatever_the_posterior():
    res = reconcile(s05_input("s05_answered.input.json"), resources(), None)
    assert res.output.gate.withheld_because == "calibration_void" and res.output.gate.calibration_id == "NONE" and res.output.temperature == 1.0


def test_alpha_with_no_threshold_in_the_certificate_fails_closed():
    res = reconcile(s05_input("s05_answered.input.json", alpha=0.05), resources(), certificate())
    assert res.output.gate.withheld_because == "calibration_void"


def test_nota_leads_when_the_none_of_these_mass_beats_every_hypothesis():
    doc = example("s05_abstained.input.json")
    doc["phenotype"] = {**doc["phenotype"], "diseases": [{"id": "SYNTH:0200", "name": "Synthetic weak disease", "posterior": 0.02}], "no_known_gene_mass": 0.5}
    doc["variants"] = []
    res = reconcile(s05_input_from(doc), resources(), certificate())
    assert res.output.gate.withheld_because == "nota_leads" and res.output.nota_mass > res.output.hypotheses[0].posterior
    assert res.output.carry_forward == [] and Abstention(**res.abstention).reason.value == "no_evidence_found"
    assert res.message.startswith("No hypothesis leads the option that none of them applies")


def test_unresolved_ancestry_uses_its_own_stratum_and_fails_closed_without_one():
    res = reconcile(s05_input("worked_case.input.json"), resources(), certificate())
    assert res.output.gate.threshold == 0.9 and "ancestry_matched_frequencies" in {n.kind for n in res.output.next_evidence}
    cert = certificate(tau=[t for t in example("s05_certificate.synthetic.json")["tau"] if t["stratum"] == "standard"])
    assert reconcile(s05_input("worked_case.input.json"), resources(), cert).output.gate.withheld_because == "calibration_void"


def test_kinds_outside_the_s05_list_are_dropped_with_a_flag_unless_extended_kinds_are_allowed():
    res = reconcile(s05_input("worked_case.input.json"), resources(), certificate())
    assert "NEXT_EVIDENCE_KIND_NOT_IN_S05:second_allele_search" in res.flags
    ext = reconcile(s05_input("worked_case.input.json"), resources(), certificate(), extended_kinds=True)
    assert "second_allele_search" in {n.kind for n in ext.output.next_evidence} and not ext.flags
    abst = reconcile(s05_input("s05_abstained.input.json"), resources(), certificate(), extended_kinds=True)
    assert {"parental_genotypes", "functional_assay"} <= {n.kind for n in abst.output.next_evidence}


def test_reconcile_is_deterministic_and_does_not_mutate_its_inputs():
    inp = s05_input("s05_abstained.input.json")
    before = inp.model_dump_json()
    assert dump(reconcile(inp, resources(), certificate())) == dump(reconcile(inp, resources(), certificate())) and inp.model_dump_json() == before


def test_a_hypothesis_without_a_gene_has_no_variants_and_no_graph_edges():
    res = reconcile(case(variants=[]), resources(), certificate())
    assert all(h.gene_symbol is None and h.variants == [] for h in res.output.hypotheses) and res.output.graph_edges == []


def test_gene_links_must_name_a_disease_id_in_the_contract_pattern():
    with pytest.raises(Exception):
        GeneDiseaseLink(gene="X", disease_id="not an id")
