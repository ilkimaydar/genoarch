"""B1: adapters from S09 (nested names, IFC03-A08 and TH29) and S05 hypotheses (TH04) into the S21 inputs."""

import copy
import json
from pathlib import Path

import pytest
from genoarch_landscape.models import LandscapeInput, PopulationInput
from genoarch_landscape_ext.upstream import UpstreamShapeError, candidate_from_ranked, candidates_from_s05, population_target_from_s09, s09_flat_block

from .helpers import base

GOLDEN = Path(__file__).resolve().parents[2] / "genoarch_target" / "examples" / "golden_output.json"
pytestmark = pytest.mark.skipif(not GOLDEN.exists(), reason="the genoarch_target golden output is not in this checkout")


def _s09():
    return json.loads(GOLDEN.read_text(encoding="utf-8"))


def test_every_s09_golden_target_becomes_a_valid_s21_target():
    for s09 in _s09():
        target = population_target_from_s09(s09, [("LOCAL-VAR-1", "missense_variant")])
        assert set(target["s09"]) == {"decision", "mechanism_set", "modalities_supported"}
        assert target["s09"]["modalities_supported"] == s09["modalities"]["supported"]
        PopulationInput.model_validate({"node": "addressable_population", "as_of": "2026-12-23", "targets": [target]})


def test_an_abstaining_s09_target_keeps_its_decision_and_gives_no_modality():
    abstained = [t for t in _s09() if t["decision"] == "abstain"]
    assert abstained and all(population_target_from_s09(t)["s09"]["modalities_supported"] == [] for t in abstained)


def test_the_variants_are_the_callers_and_not_read_from_s09():
    s09 = copy.deepcopy(_s09()[0])
    s09["variants"] = [{"id": "SHOULD-NOT-BE-COPIED"}]
    assert population_target_from_s09(s09)["variants"] == []
    assert "SHOULD-NOT" not in json.dumps(population_target_from_s09(s09, [("V1", "c")]))


@pytest.mark.parametrize("drop", [("decision",), ("mechanism", "set"), ("modalities", "supported"), ("target", "gene"), ("target", "disease")])
def test_a_missing_s09_field_is_a_closed_error_that_repeats_no_value(drop):
    s09 = copy.deepcopy(_s09()[0])
    holder = s09
    for key in drop[:-1]:
        holder = holder[key]
    del holder[drop[-1]]
    with pytest.raises(UpstreamShapeError) as err:
        population_target_from_s09(s09)
    assert err.value.code in {"missing_s09_field", "missing_s09_target"}


def test_the_flat_block_is_read_from_the_nested_names():
    assert s09_flat_block({"decision": "proceed", "mechanism": {"set": ["LoF"]}, "modalities": {"supported": ["x"]}}) == {
        "decision": "proceed",
        "mechanism_set": ["LoF"],
        "modalities_supported": ["x"],
    }


HYPOTHESES = [
    {"rank": 2, "disease_id": "SYNTH:DIS_B", "gene_symbol": "GENE_B", "variants": ["LOCAL-V"], "posterior": 0.4, "evidence_ids": ["e1"]},
    {"rank": 1, "disease_id": "SYNTH:DIS_A", "gene_symbol": "GENE_A", "variants": ["LOCAL-V"], "posterior": 0.5, "evidence_ids": ["e2"]},
    {"rank": 3, "disease_id": None, "gene_symbol": "GENE_X"},
    {"rank": 4, "disease_id": "OMIM:123456", "gene_symbol": "GENE_Y"},
    {"rank": 5, "disease_id": "SYNTH:DIS_A", "gene_symbol": "GENE_A2"},
    {"rank": 6, "disease_id": "SYNTH:DIS_C", "gene_symbol": "GENE_C"},
    {"rank": 7, "disease_id": "SYNTH:DIS_D", "gene_symbol": "GENE_D"},
]
LOOKUP = {"GENE_A": "SYNTH:GENE_A", "GENE_A2": "SYNTH:GENE_A2", "GENE_B": "SYNTH:GENE_B"}


def test_s05_hypotheses_become_candidates_in_rank_order_with_typed_skips():
    candidates, skipped = candidates_from_s05(HYPOTHESES, LOOKUP)
    assert [c["rank"] for c in candidates] == [1, 2, 6]
    assert candidates[0]["genes"] == [{"ensembl": "SYNTH:GENE_A", "symbol": "GENE_A"}, {"ensembl": "SYNTH:GENE_A2", "symbol": "GENE_A2"}]
    assert "genes" not in candidates[2]  # GENE_C is not in the lookup table: no id is invented
    assert skipped == [
        {"rank": 3, "reason": "no_disease_id"},
        {"rank": 4, "reason": "unsupported_identifier_form"},
        {"rank": 7, "reason": "beyond_max_candidates"},
    ]


def test_nothing_but_rank_disease_and_gene_is_copied_from_a_hypothesis():
    candidates, _ = candidates_from_s05(HYPOTHESES, LOOKUP)
    text = json.dumps(candidates)
    assert "LOCAL-V" not in text and "posterior" not in text and "evidence" not in text


def test_the_candidates_make_a_valid_s21_input():
    candidates, _ = candidates_from_s05(HYPOTHESES, LOOKUP)
    block = dict(base.landscape_input(), candidates=candidates)
    assert len(LandscapeInput.model_validate(block).candidates) == 3


def test_candidate_from_ranked_checks_the_origin_and_the_identifier_form():
    assert candidate_from_ranked(1, "ORPHA:79241", "user", label="x")["disease"] == {"id": "ORPHA:79241", "label": "x"}
    with pytest.raises(ValueError):
        candidate_from_ranked(1, "ORPHA:79241", "S99")
    with pytest.raises(ValueError):
        candidate_from_ranked(1, "EFO:0000001", "S08")


def test_a_rejected_identifier_or_target_is_a_closed_code_and_repeats_no_value():
    """VER16-11: the pydantic message of a model repeats the failing value unless the model hides it; the adapters give a closed code instead, so no local
    variant travels in an error even through a model that does not hide its input."""
    canary = "take 50 mg daily LOCALCANARY"
    with pytest.raises(UpstreamShapeError) as bad_id:
        candidate_from_ranked(1, canary, "S05")
    assert bad_id.value.code == "unsupported_identifier_form" and "LOCALCANARY" not in str(bad_id.value)
    s09 = {
        "decision": "proceed",
        "target": {"gene": {"ensembl": "ENSG00000000001", "symbol": "GENE_B"}, "disease": {"id": "SYNTH:DIS_B"}},
        "mechanism": {"set": ["loss_of_function"]},
        "modalities": {"supported": ["allele_selective_reduction"]},
    }
    with pytest.raises(UpstreamShapeError) as bad_target:
        population_target_from_s09(s09, [(canary, "missense_variant")])
    assert bad_target.value.code == "invalid_s21_target" and "LOCALCANARY" not in str(bad_target.value)
