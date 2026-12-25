"""A24 and A25 (S04 and S03 to S05): flat rows, the S03 join, models, gene inheritance, Step 1 evidence. Round trip: the S05 model validates the result."""
from __future__ import annotations

import copy

import pytest
from genoarch_evidence import assess
from genoarch_handoff_chain import (
    HandoffRefused,
    PermitPolicy,
    build_s04_input,
    build_s05_input,
    flatten_variants,
    gene_moi_for_s05,
    phenotype_input,
    s05_accepts,
    s05_models,
)
from genoarch_phenotyping import NextPhenotype, RankedDisease, Ranking, S1dResult
from genoarch_reconcile.models_s05 import S01Evidence
from handoff_chain_helpers import load

COMMON_ID, RARE_A, RARE_B, UNRESOLVED = "2-200000200-G-A", "3-300000300-T-C", "3-300000900-G-A", "7-100000100-C-T"
SINGLETON = {"singleton": True, "recessive": True, "denovo": "n/a", "segregation": "n/a", "mito": "n/a"}


def run_s04(s03):
    s04_input, _ = build_s04_input(s03, case_id="case_abcdefgh", build="GRCh38")
    return assess(s04_input)


def test_round_trip_s03_to_s04_to_s05_input_validates_in_the_s05_model():
    s03 = load("s03_output.synthetic.json")
    built = build_s05_input(case_id="case_abcdefgh", knowledge_asof="2026-12-25T08:00:00Z", s04_output=run_s04(s03), s03_output=s03,
                            gene_context={"GENE_C": {"moi": "AR"}, "GENE_A": {"moi": "AD"}, "GENE_B": {"moi": "unknown"}})
    ids = [v.id for v in built.input.variants]
    assert ids == [COMMON_ID, RARE_A, RARE_B] and str(built.input.knowledge_asof) == "2026-12-25"
    common = built.input.variants[0]
    assert (common.tier, common.freq_state, common.p_calibrated) == (None, "COMMON", None)
    assert built.input.variants[1].tier == "VUS" and built.input.variants[1].freq_state == "RARE_RESOLVED"
    assert built.input.gene_moi == {"GENE_A": ["AD"], "GENE_C": ["AR"]}  # unknown is left out
    assert built.held_variants == ((UNRESOLVED, "P_BAYES_MISSING"),) and built.held_models == (("de_novo", "MODEL_ENTRY_HELD"),)
    assert [m.variants for m in built.input.models["ar_comp_het"]] == [[RARE_A, RARE_B]] and "VUS_GAIN_UNIT_DIFFERS" in built.notes
    assert built.input.phenotype is None  # genotype-led


def test_calibrated_probability_object_is_flattened_to_its_value():
    s03 = load("s03_output.synthetic.json")
    s04 = copy.deepcopy(run_s04(s03))
    s04["variants"][1]["probability"]["p_calibrated"] = {"value": 0.31, "lo95": 0.2, "hi95": 0.4, "n": 120}
    rows = flatten_variants(s04, s03).variants
    assert rows[1]["p_calibrated"] == 0.31 and rows[1]["tier"] == "VUS"


def test_a_missing_frequency_state_or_probability_holds_the_variant_with_a_reason():
    s03 = copy.deepcopy(load("s03_output.synthetic.json"))
    s04 = run_s04(s03)
    del next(v for v in s03["variants"] if v["id"] == RARE_A)["freq"]
    flat = flatten_variants(s04, s03)
    assert (RARE_A, "FREQ_STATE_MISSING") in flat.held and RARE_A not in [r["id"] for r in flat.variants]


def test_ids_that_s05_refuses_are_held_not_dropped_and_not_rewritten():
    s03 = load("s03_output.synthetic.json")
    s04 = copy.deepcopy(run_s04(s03))
    s04["variants"][1]["id"] = "MT-100-A-G"
    flat = flatten_variants(s04, s03)
    carried = "MT-100-A-G" in [r["id"] for r in flat.variants]
    assert carried == s05_accepts("MT-100-A-G")  # S05's installed pattern decides; today it refuses MT keys, and a widened pattern opens the gate by itself
    assert carried or ("MT-100-A-G", "S05_PATTERN_REFUSES_MT") in flat.held


def test_a_model_entry_with_a_held_variant_is_held_whole():
    s03 = load("s03_output.synthetic.json")
    models, held = s05_models(s03, [RARE_A])
    assert models == {} and set(held) == {("ar_comp_het", "MODEL_ENTRY_HELD"), ("de_novo", "MODEL_ENTRY_HELD")}


def test_permits_drop_a_family_and_another_policy_keeps_it():
    s03 = copy.deepcopy(load("s03_output.synthetic.json"))
    s03["models"]["ar_comp_het"][0]["flags"] = []
    singleton = dict(SINGLETON, recessive="n/a")
    kwargs = dict(case_id="case_abcdefgh", knowledge_asof="2026-12-25", s04_output=run_s04(s03), s03_output=s03)
    dropped = build_s05_input(permits=singleton, **kwargs)
    assert dropped.dropped_families == (("ar_comp_het", "recessive"),) and "ar_comp_het" not in dropped.input.models
    kept = build_s05_input(permits=singleton, policy=PermitPolicy(drop_when="false_only"), **kwargs)
    assert kept.dropped_families == () and "ar_comp_het" in kept.input.models


def test_a_bad_input_is_refused_without_naming_values():
    with pytest.raises(HandoffRefused) as error:
        flatten_variants({"variants": "nope"}, {})
    assert error.value.code == "S05_ROW_INVALID"
    s03 = load("s03_output.synthetic.json")
    with pytest.raises(HandoffRefused) as bad:
        build_s05_input(case_id="case_abcdefgh", knowledge_asof="not a day", s04_output=run_s04(s03), s03_output=s03)
    assert bad.value.code == "ASOF_INVALID"
    with pytest.raises(HandoffRefused) as xl:
        gene_moi_for_s05({"G": {"moi": "XL"}})
    assert xl.value.code == "MOI_X_LINKED_AMBIGUOUS"


class Step1Shipped:
    """What the shipped Step 1 package returns: no `s1c` and no run id."""

    s1a, s1b, s1d = None, None, S1dResult(verdict="proceed", score=0.8, threshold=0.5, reason_code="SCORE_AT_OR_ABOVE_TAU", message="", next_evidence=[])


class Step1Full(Step1Shipped):
    s1c = Ranking(diseases=(RankedDisease("OMIM:900001", 0.55, ("SYNTHG1",)), RankedDisease("ORPHA:900002", 0.25, ("SYNTHG2",))), n_universe=500,
                  next_phenotypes=(NextPhenotype("HP:0000001", "All", 0.4),))


def test_the_shipped_step1_result_gives_genotype_led_and_names_what_is_missing():
    result = phenotype_input(Step1Shipped(), ontology_release="v1", annotation_release="a1")
    assert result.evidence is None and result.mode == "genotype_led"
    assert set(result.missing) == {"s1c", "calibration_run_id", "no_known_gene_mass"}


def test_a_full_step1_result_with_stated_facts_gives_the_s05_evidence_through_the_existing_adapter():
    result = phenotype_input(Step1Full(), ontology_release="v1", annotation_release="a1", calibration_run_id="run_syn", no_known_gene_mass=0.1)
    assert isinstance(result.evidence, S01Evidence) and result.mode == "phenotype_and_genotype" and result.missing == ()
    assert [d.id for d in result.evidence.diseases] == ["OMIM:900001", "ORPHA:900002"] and result.evidence.calibration_run_id == "run_syn"
    s03 = load("s03_output.synthetic.json")
    built = build_s05_input(case_id="case_abcdefgh", knowledge_asof="2026-12-25", s04_output=run_s04(s03), s03_output=s03, phenotype=result.evidence)
    assert built.input.phenotype is not None
