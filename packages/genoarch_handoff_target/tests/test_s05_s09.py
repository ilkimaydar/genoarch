"""S05 to S09 (IFC03 rows 2 to 6): a hypothesis becomes an S09 target; nothing is invented."""

from __future__ import annotations

from datetime import date

import pytest
from genoarch_handoff_target import HandoffRefused, Settings
from genoarch_handoff_target.ids import GeneTables
from genoarch_handoff_target.s05_s09 import collapse_moi, hypothesis_to_target
from genoarch_reconcile.models_s05 import Gate, Hypothesis

TABLES = GeneTables(ensembl_by_symbol={"GENE_C": "SYNTH:GENE_C"}, hgnc_by_symbol={"GENE_C": "HGNC:0"})
ANNOTATIONS = {"1-100-A-T": {"consequence": "stop_gained"}}


def hypothesis(**changes):
    base = {
        "rank": 1,
        "disease_id": "MONDO:0000000",
        "gene_symbol": "GENE_C",
        "variants": ["1-100-A-T"],
        "posterior": 0.6,
        "log_lr_phenotype": 0.0,
        "log_lr_genotype": 0.0,
        "evidence_ids": ["e1"],
    }
    base.update(changes)
    return Hypothesis(**base)


def run(hyp=None, **kwargs):
    args = {"case_date": date(2026, 12, 25), "tables": TABLES, "gene_moi": {"GENE_C": ["AR"]}, "variant_annotations": ANNOTATIONS}
    args.update(kwargs)
    return hypothesis_to_target(hyp or hypothesis(), **args)


def gate(answered=True):
    return Gate(answered=answered, confidence=0.5, margin=0.1, target_risk=0.1, calibration_id="c1", withheld_because=None if answered else "below_threshold")


def test_round_trip_builds_an_s09_target():
    result = run()
    assert result.target.gene.symbol == "GENE_C"
    assert result.target.gene.ensembl == "SYNTH:GENE_C"
    assert result.target.disease.id == "MONDO:0000000"
    assert result.target.moi == "AR"
    assert [v.id for v in result.target.variants] == ["1-100-A-T"]
    assert result.as_of == "2026-12-25"
    assert result.default_assumed == ()


@pytest.mark.parametrize(
    ("changes", "kwargs", "code"),
    [
        ({"disease_id": None}, {}, "HO_DISEASE_ABSENT"),
        ({"gene_symbol": None}, {}, "HO_GENE_UNMAPPED"),
        ({"gene_symbol": "GENE_Z"}, {}, "HO_GENE_UNMAPPED"),
        ({"variants": ["1-200-C-G"]}, {}, "HO_VARIANT_ANNOTATION_MISSING"),
    ],
)
def test_negative_refusals_never_invent_a_value(changes, kwargs, code):
    with pytest.raises(HandoffRefused) as caught:
        run(hypothesis(**changes), **kwargs)
    assert caught.value.refusal.code == code
    assert len(caught.value.refusal.detail) <= 300


def test_a_refusal_does_not_echo_the_input_value():
    with pytest.raises(HandoffRefused) as caught:
        run(hypothesis(gene_symbol="GENE_Z"))
    assert "GENE_Z" not in caught.value.refusal.detail


def test_moi_collapse_and_the_default_assumed_choice():
    several = {"GENE_C": ["AR", "AD"]}
    assert collapse_moi(several, "GENE_C", Settings()) == "unknown"
    assert collapse_moi({}, "GENE_C", Settings()) == "unknown"
    assert collapse_moi({"GENE_C": ["AR"]}, "GENE_C", Settings()) == "AR"
    with pytest.raises(HandoffRefused) as caught:
        collapse_moi(several, "GENE_C", Settings(moi_when_several="refuse"))
    assert caught.value.refusal.code == "HO_MOI_AMBIGUOUS"
    labelled = run(gene_moi=several)
    assert labelled.target.moi == "unknown"
    assert any(label.startswith("DEFAULT_ASSUMED:moi_when_several=unknown") for label in labelled.default_assumed)


def test_a_withheld_s05_gate_is_passed_with_a_note_or_refused():
    passed = run(gate=gate(answered=False))
    assert passed.notes and any("withheld" in note for note in passed.notes)
    assert any(label.startswith("DEFAULT_ASSUMED:s05_withheld=pass_with_note") for label in passed.default_assumed)
    with pytest.raises(HandoffRefused) as caught:
        run(gate=gate(answered=False), settings=Settings(s05_withheld="refuse"))
    assert caught.value.refusal.code == "HO_S05_WITHHELD"
