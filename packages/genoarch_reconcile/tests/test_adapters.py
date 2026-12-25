"""Adapters to the sibling packages: S01 (genoarch_phenotyping), S19 (genoarch_schema) and the chain S05 to 5b. Inputs are synthetic."""
import pytest
from _util import certificate, example, resources
from genoarch_phenotyping import NextPhenotype, RankedDisease, Ranking, S1dResult
from genoarch_reconcile import S05Input, S05Resources, rank_candidates, reconcile
from genoarch_reconcile.adapters import (
    candidates_from_s01_next,
    candidates_from_s04,
    gene_links_from_ranking,
    ledger_from_case,
    s01_evidence_from_step1,
    s05_ref_from_result,
)
from genoarch_reconcile.models_s05 import S04Variant
from genoarch_reconcile.models_sb5 import S5bInput
from genoarch_schema import CaseSpec


def case_spec(**changes):
    base = {"case_id": "case_example0001", "created_year": 2026, "requested_stages": ["phenotype_rank"], "schema_version": "2.0"}
    return CaseSpec.model_validate({**base, **changes})


def prior(test_id, method, build="GRCh37"):
    return {"analysis_scope": "EXOME_OR_GENOME_WIDE", "coverage": "NONE", "data_available": ["REPORT_ON_FILE"], "design": "PROBAND_ONLY",
            "gene_count": "NOT_APPLICABLE", "genome_build": build, "method": method, "reanalysis": "NONE_SINCE_REPORT", "report_year": 2018,
            "result": "NEGATIVE", "setting": "CLINICAL", "test_id": test_id}


def test_ledger_listed_keeps_one_lower_case_key_per_method():
    case = case_spec(assembly="GRCh37", prior_tests_status="LISTED", prior_tests=[prior("T01", "EXOME"), prior("T02", "RNA_SEQ"), prior("T03", "EXOME")])
    assert ledger_from_case(case).tests_done == ["exome", "rna_seq"]


def test_unknown_prior_testing_is_a_missing_ledger_not_an_empty_one():
    assert ledger_from_case(case_spec()) is None


def test_none_done_is_an_empty_ledger():
    ledger = ledger_from_case(case_spec(prior_tests_status="NONE_DONE"))
    assert ledger is not None and ledger.tests_done == []


def ranking():
    return Ranking(diseases=(RankedDisease("OMIM:900001", 0.55, ("SYNTHG1",)), RankedDisease("ORPHA:900002", 0.25, ("SYNTHG1", "SYNTHG2")),
                             RankedDisease("OMIM:900003", 0.05)),
                   n_universe=500, next_phenotypes=(NextPhenotype("HP:0000001", "All", 0.4),))


def s1d(verdict="proceed"):
    if verdict == "proceed":
        return S1dResult(verdict="proceed", score=0.8, threshold=0.5, reason_code="SCORE_AT_OR_ABOVE_TAU", message="", next_evidence=[])
    return S1dResult(verdict="abstain", score=0.2, threshold=0.5, reason_code="SCORE_BELOW_TAU", message="Not enough phenotype evidence to proceed.",
                     next_evidence=[])


def test_step1_ranking_becomes_s05_phenotype_evidence_and_gene_links():
    ev = s01_evidence_from_step1(ranking(), s1d(), names={"OMIM:900001": "Synthetic disease one"}, ontology_release="v2026-09-01",
                                 annotation_release="SYNTH-ann",
                                 calibration_run_id="SYNTH-run", no_known_gene_mass=0.1)
    assert [d.id for d in ev.diseases] == ["OMIM:900001", "ORPHA:900002", "OMIM:900003"] and ev.diseases[0].name == "Synthetic disease one"
    assert ev.diseases[1].name == "ORPHA:900002" and ev.verdict == "proceed" and ev.open_world_p is None
    links = gene_links_from_ranking(ranking())
    assert [(k.gene, k.disease_id) for k in links] == [("SYNTHG1", "OMIM:900001"), ("SYNTHG1", "ORPHA:900002"), ("SYNTHG2", "ORPHA:900002")]


def test_an_abstained_step1_verdict_leaves_a_genotype_led_result_when_variants_exist_and_nothing_when_they_do_not():
    ev = s01_evidence_from_step1(ranking(), s1d("abstain"), ontology_release="v2026-09-01", annotation_release="SYNTH-ann", calibration_run_id="SYNTH-run",
                                 no_known_gene_mass=0.1)
    base = {**example("s05_answered.input.json"), "phenotype": ev.model_dump()}
    led = reconcile(S05Input(**base), resources(), certificate())
    assert led.output.mode == "genotype_led" and "PHENOTYPE_ABSTAINED_UPSTREAM" in led.flags and led.output.hypotheses
    none = reconcile(S05Input(**{**base, "variants": None}), resources(), certificate())
    assert none.output.hypotheses == [] and none.output.gate.answered is False
    assert none.abstention is not None and none.abstention["reason"] == "upstream_abstained" and none.output.carry_forward == []


def test_the_5b_view_of_an_s05_result_carries_scores_and_the_nota_offset_sign():
    result = reconcile(S05Input(**example("s05_answered.input.json")), S05Resources(**example("s05_resources.synthetic.json")), certificate())
    ref = s05_ref_from_result(result, certificate())
    assert [h.rank for h in ref.hypotheses] == [h.rank for h in result.output.hypotheses] and ref.temperature == result.output.temperature
    assert ref.hypotheses[0].score == pytest.approx(result.output.hypotheses[0].log_lr_phenotype + result.output.hypotheses[0].log_lr_genotype)
    shifted = s05_ref_from_result(result, certificate(nota_offset=0.5))
    assert shifted.nota_score == -0.5 and ref.nota_score == 0.0


def test_chain_s05_then_5b_runs_and_ranks_with_non_negative_gain():
    result = reconcile(S05Input(**example("s05_abstained.input.json")), resources(), certificate())
    ref = s05_ref_from_result(result, certificate())
    base = example("5b.input.json")
    inp = S5bInput(**{**base, "s05": ref.model_dump()})
    out = rank_candidates(inp)
    assert not out.abstained and out.ranked
    assert all(r.eig_bits_s05 >= 0 for r in out.ranked)


def test_s01_next_phenotypes_pass_the_producers_number_through_with_its_unit():
    cands = candidates_from_s01_next(ranking().next_phenotypes)
    assert len(cands) == 1 and cands[0].source == "S01" and cands[0].source_value["value"] == 0.4 and "own prior" in cands[0].source_value["unit"]
    assert cands[0].likelihood is None


def test_s04_rows_keep_their_own_numbers_and_get_a_kind_from_the_evidence_code():
    v = S04Variant(id="1-100-A-C", gene="SYNTHG1", tier="VUS", p_bayes=0.2, freq_state="RARE_RESOLVED", vus_resolution=[
        {"evidence_code": "PS2", "info_gain_bits": 0.9}, {"evidence_code": "PS3", "gain_per_cost": 1.5}, {"evidence_code": "PM1"}])
    cands = candidates_from_s04([v], {"1-100-A-C": 1})
    assert [c.kind for c in cands] == ["parental_genotypes", "functional_assay", "variant_reclassification"]
    assert cands[0].source_value["name"] == "info_gain_bits" and cands[1].source_value["name"] == "gain_per_cost" and cands[2].source_value is None
    assert all(c.target_ranks == [1] and "not bits" in (c.source_value or {"unit": "not bits"})["unit"] for c in cands)
