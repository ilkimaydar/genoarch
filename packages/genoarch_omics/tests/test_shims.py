"""The Step 5 integration shim: S05 hypotheses become S07 candidates; whatever S05 does not carry fails safe."""

import pytest
from genoarch_omics import S05Hypothesis, S05Ranked, S07Input, candidates_from_s05, parse_model, run_s07
from pydantic import ValidationError


def ranked():
    return S05Ranked.model_validate(
        {
            "knowledge_asof": "2026-12-23",
            "nota_mass": 0.1,
            "hypotheses": [
                {"rank": 2, "disease_id": "ORPHA:100", "gene_symbol": "GENEB", "variants": ["5-70000300-C-T"], "posterior": 0.3},
                {"rank": 1, "disease_id": "MONDO:200", "gene_symbol": "GENEA", "variants": ["3-50000200-G-A", "3-50000300-C-T"], "posterior": 0.5},
                {"rank": 3, "disease_id": "ORPHA:300", "gene_symbol": "GENEC", "variants": [], "posterior": 0.05},
                {"rank": 4, "gene_symbol": None, "variants": ["1-100-A-C"], "posterior": 0.05},
            ],
        }
    )


def test_mapping_orders_by_rank_and_leaves_out_hypotheses_without_a_variant_or_gene():
    candidates, nota, left_out = candidates_from_s05(ranked(), {1: "LoF_NMD"})
    assert [c.id for c in candidates] == ["h1", "h2"] and nota == 0.1 and left_out == [3, 4]
    assert candidates[0].variant == "3-50000200-G-A"  # the first variant of a hypothesis; a compound model is not split here
    assert [c.mechanism for c in candidates] == ["LoF_NMD", "unknown"]  # a missing mechanism fails safe: no lane can contradict it
    assert [c.prior for c in candidates] == [0.5, 0.3]


def test_unknown_mechanism_candidates_can_never_be_contradicted():
    candidates, nota, _ = candidates_from_s05(ranked())
    raw = {
        "case_id": "SYN-SHIM",
        "knowledge_asof": "2026-12-23",
        "assay_date": "2026-10-01",
        "tissue": "cultured_fibroblast",
        "nota_prior": nota,
        "candidates": [c.model_dump(mode="json") for c in candidates],
        "lanes": [],
    }
    out = run_s07(parse_model(S07Input, raw))
    assert out.verdict == "skipped" and all(c.lr == 1.0 for c in out.candidates)


def test_the_shim_is_strict():
    with pytest.raises(ValidationError):
        S05Hypothesis.model_validate({"rank": 1, "posterior": 0.5, "patient_name": "x"})
    with pytest.raises(ValidationError):
        S05Hypothesis.model_validate({"rank": 1, "posterior": 1.5})
    with pytest.raises(ValidationError):
        S05Hypothesis.model_validate({"rank": 1, "posterior": 0.5, "variants": ["not a variant"]})
