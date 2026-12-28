"""The modality-fit table and its engine (S09 section 4; acceptance test AT1)."""

import pytest
from genoarch_target import modality
from genoarch_target.vocab import CLASSES, CONDITIONS, ROWS, TABLE

from ._helpers import load

ALL_TRUE = {name: True for names in CONDITIONS.values() for name in names}


def test_invariants_hold_over_all_eight_subsets():
    assert modality.check_invariants() == 8
    assert len(list(modality.all_sets())) == 8


def test_gof_example_reproduces_the_spec_lists():
    facts = {"heterozygous": True, "mutant_allele_distinguishable": True, "partial_loss_tolerated": False, "pathway_context_available": None}
    got = modality.fit({"GoF"}, facts)
    spec = load("s09/S09_worked_example.synthetic.json")["outputs"][0]["modalities"]
    for key in ("supported", "conditional", "not_applicable", "blocked", "not_offered"):
        assert got[key] == spec[key], key
    assert got["decision"] == "proceed" and got["direction"] == "decrease"


def test_lof_blocks_both_reduction_rows_and_unknown_never_becomes_false():
    got = modality.fit({"LoF"}, {})
    assert got["blocked"] == ["allele_selective_reduction", "total_reduction"]
    assert got["supported"] == [] and got["not_applicable"] == []
    assert {c["id"] for c in got["conditional"]} == {"augment_or_replace", "potentiate_correct_readthrough", "redirect_splicing", "substrate_or_pathway_offset"}
    assert all(c["unmet"] for c in got["conditional"])  # an unknown fact is listed as unmet, never as "not applicable"
    assert got["not_offered"] == []


def test_a_false_condition_makes_a_row_not_applicable_and_a_missing_one_does_not():
    facts = dict(ALL_TRUE, coding_sequence_fits_vector=False)
    assert "augment_or_replace" in modality.fit({"LoF"}, facts)["not_applicable"]
    assert "augment_or_replace" in [
        c["id"] for c in modality.fit({"LoF"}, {k: v for k, v in facts.items() if k != "coding_sequence_fits_vector"})["conditional"]
    ]


@pytest.mark.parametrize(
    ("mech", "code"),
    [(set(), "MECHANISM_UNKNOWN"), ({"LoF", "GoF"}, "MECHANISM_CONFLICT"), ({"LoF", "DN"}, "MECHANISM_CONFLICT"), ({"LoF", "GoF", "DN"}, "MECHANISM_CONFLICT")],
)
def test_empty_and_opposite_sets_abstain(mech, code):
    got = modality.fit(mech, ALL_TRUE)
    assert got == {"decision": "abstain", "code": code}


def test_two_classes_in_one_direction_do_not_abstain():
    got = modality.fit({"GoF", "DN"}, ALL_TRUE)
    assert got["decision"] == "proceed" and got["direction"] == "decrease"
    assert "substrate_or_pathway_offset" in got["not_offered"]  # DN has no rule there: a row is offered only if every class indicates it


def test_no_row_means_no_modality_fit_which_is_a_finding_not_an_abstention():
    got = modality.fit({"DN"}, {"heterozygous": False, "partial_loss_tolerated": False})
    assert got["decision"] == "no_modality_fit" and got["supported"] == [] and got["conditional"] == []


def test_unknown_class_is_refused():
    with pytest.raises(ValueError, match="unknown mechanism class"):
        modality.fit({"LoF", "XX"}, {})


def test_audit_has_one_line_per_row_and_explains_blocks():
    got = modality.fit({"GoF"}, {})
    assert [line["row"] for line in got["audit"]] == list(ROWS)
    blocked = {line["row"]: line for line in got["audit"] if line["outcome"] == "blocked"}
    assert set(blocked) == {"augment_or_replace", "potentiate_correct_readthrough"} and blocked["augment_or_replace"]["blocked_by"] == ["GoF"]
    assert modality.row_outcome("total_reduction", {"GoF", "DN"}, ALL_TRUE)["cells"] == {"GoF": "+", "DN": "+"}


def test_considered_rows_are_the_rows_every_class_indicates():
    assert modality.considered_rows({"LoF"}) == ["augment_or_replace", "potentiate_correct_readthrough", "redirect_splicing", "substrate_or_pathway_offset"]
    assert modality.considered_rows({"GoF"}) == ["allele_selective_reduction", "total_reduction", "substrate_or_pathway_offset"]
    assert modality.considered_rows(set()) == []


def test_direction_helpers():
    assert modality.direction_of({"LoF"}) == "increase" and modality.direction_of({"GoF", "DN"}) == "decrease"
    assert modality.direction_of({"LoF", "GoF"}) == "undetermined" and modality.direction_of(set()) == "undetermined"
    assert modality.spans_opposite_directions({"LoF", "DN"}) and not modality.spans_opposite_directions({"GoF", "DN"})


def test_table_cells_are_closed():
    assert {sym for row in TABLE.values() for sym in row.values()} == {"+", "x", "-"}
    assert set(CLASSES) == {c for row in TABLE.values() for c in row}
