"""VER18-036: eight copied-field choices of the target adapters that the reviewers' mutation run survived (flips x52-04, -06, -12, -13, -15, -18, -20, -24).

Each test reads one value that a real S09 output carries and checks that the adapter keeps it (or drops it by the stated rule). All inputs are synthetic.
The S09 fixture holds no integer `n_cal`, so the first test sets one on a copy.
"""

from __future__ import annotations

import copy
from datetime import date

import pytest
from genoarch_handoff_target import HandoffRefused, Settings
from genoarch_handoff_target.gate import s21_decision, split_reason
from genoarch_handoff_target.ids import GeneTables
from genoarch_handoff_target.s05_s09 import collapse_moi, hypothesis_to_target
from genoarch_handoff_target.to_s15 import PinTable, envelope_from_s09, s15_target
from genoarch_reconcile.models_s05 import Hypothesis

from .helpers import s09_outputs

DAY = date(2026, 12, 25)


def envelope(out, pins=None):
    return envelope_from_s09([out], pins if pins is not None else PinTable(), version="v1", case_date=DAY)


def pins_of(out) -> PinTable:
    pins = PinTable()
    pins.add_all(out["resources"])
    return pins


def test_the_risk_ledger_keeps_a_whole_number_n_cal_and_drops_every_other_value():
    """x52-04: `n_cal` is copied only when it is an integer; the S09 per-class dictionary and a missing value become None."""
    out = s09_outputs()[0]
    assert envelope(out).risk_ledger.n_cal is None  # the fixture has none
    out["risk_ledger"]["n_cal"] = 7
    assert envelope(out).risk_ledger.n_cal == 7
    out["risk_ledger"]["n_cal"] = {"DN": 48, "GoF": 61, "LoF": 212}
    assert envelope(out).risk_ledger.n_cal is None


@pytest.mark.parametrize(
    "item,expected",
    [
        ({"reason": "licence_forbids", "detail": "d text"}, "d text"),
        ({"reason": "licence_forbids", "message": "m text"}, "m text"),
        ({"reason": "licence_forbids", "detail": "d text", "message": "m text"}, "d text"),
        ({"reason": "insufficient_credits"}, "insufficient_credits"),
        ({"reason": "insufficient_credits", "detail": "   "}, "insufficient_credits"),
    ],
    ids=["detail", "message", "detail-wins", "reason-fallback", "blank-detail-falls-back"],
)
def test_a_denial_keeps_the_text_the_stage_gave_and_falls_back_to_the_reason_word(item, expected):
    """x52-06: the licence or credit denial carries the stage's own words when there are any, else the reason word."""
    assert split_reason(item).detail == expected


@pytest.mark.parametrize("disease_id", ["OMIM:123456", "MONDO:12"], ids=["prefix-outside", "number-malformed"])
def test_a_disease_id_is_refused_when_either_the_prefix_or_the_number_is_outside_the_s09_domain(disease_id):
    """x52-12: the two halves of the check are joined by `or`; each half alone must refuse."""
    hypothesis = Hypothesis(
        rank=1, disease_id=disease_id, gene_symbol="GENE_C", variants=["1-100-A-T"], posterior=0.6, log_lr_phenotype=0.0, log_lr_genotype=0.0,
        evidence_ids=["e1"],
    )
    tables = GeneTables(ensembl_by_symbol={"GENE_C": "SYNTH:GENE_C"}, hgnc_by_symbol={"GENE_C": "HGNC:0"})
    with pytest.raises(HandoffRefused) as caught:
        hypothesis_to_target(
            hypothesis, case_date=DAY, tables=tables, gene_moi={}, variant_annotations={"1-100-A-T": {"consequence": "stop_gained"}}
        )
    assert caught.value.refusal.code == "HO_DISEASE_OUT_OF_DOMAIN"


def test_one_listed_mode_of_inheritance_is_kept_whatever_the_setting_for_several():
    """x52-13: one mode is returned also under `refuse`; none gives `unknown`; two give `unknown` or the refusal by the setting (reviewer flip `>= 1` is
    equivalent: the single-mode return comes first, so no input can tell it apart)."""
    refuse = Settings(moi_when_several="refuse")
    assert collapse_moi({"G": ["AR"]}, "G", refuse) == "AR" and collapse_moi({"G": ["AR"]}, "G", Settings()) == "AR"
    assert collapse_moi({}, "G", refuse) == "unknown" and collapse_moi({"G": ["not a mode"]}, "G", refuse) == "unknown"
    assert collapse_moi({"G": ["AR", "AD"]}, "G", Settings()) == "unknown"
    with pytest.raises(HandoffRefused) as caught:
        collapse_moi({"G": ["AR", "AD"]}, "G", refuse)
    assert caught.value.refusal.code == "HO_MOI_AMBIGUOUS"


def test_the_flat_s21_view_keeps_the_supported_modalities_and_an_absent_block_gives_none():
    """x52-15."""
    out = s09_outputs()[0]
    assert s21_decision(out).modalities_supported == ["potentiate_correct_readthrough"]
    out["modalities"] = None
    assert s21_decision(out).modalities_supported == []


def test_the_s15_target_row_keeps_every_negative_evidence_entry_with_its_typed_fields():
    """x52-18."""
    out = s09_outputs()[0]
    row = s15_target(out, pins_of(out))
    assert len(row.negative_evidence) == len(out["negative_evidence"]) == 11
    first = row.negative_evidence[0]
    assert (first.claim, first.status, first.as_of) == ("no_chemical_probe", "NOT_ASSESSED_LICENCE", DAY)
    out["negative_evidence"] = []
    assert s15_target(out, pins_of(out)).negative_evidence == []


def test_the_envelope_names_the_gene_symbol_it_ran_for_and_falls_back_to_the_ensembl_id():
    """x52-20."""
    out = s09_outputs()[0]
    assert envelope(out).ran_for == ["GENE_C"]
    bare = copy.deepcopy(out)
    bare["target"]["gene"].pop("symbol")
    assert envelope(bare).ran_for == ["SYNTH:GENE_C"]


def test_the_constraint_number_points_to_the_one_pin_whose_version_is_in_the_panel_text():
    """x52-24: the fixture panel says `OT 26.09` and one of four pins is `26.09`; other panel texts fall back to the S09 ledger."""
    out = s09_outputs()[0]
    pins = pins_of(out)
    assert [p.version_label for p in pins.pins()].count("26.09") == 1
    assert s15_target(out, pins).constraint_lof_oe_upper.prov == ["pin:1"]
    none_matches = copy.deepcopy(out)
    none_matches["panels"]["constraint"]["version"] = "no version text of any pin"
    assert s15_target(none_matches, pins).constraint_lof_oe_upper.prov == ["ledger:S09"]
    two_match = copy.deepcopy(out)
    two_match["panels"]["constraint"]["version"] = "OT 26.09 and SYNTH-MANE-PIN"
    assert s15_target(two_match, pins).constraint_lof_oe_upper.prov == ["ledger:S09"]
