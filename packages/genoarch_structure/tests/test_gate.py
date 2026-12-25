"""Task 10: the two exact messages of spec section 5, the wording of the other stops, next evidence and the research-use notice."""

import json

import pytest
from genoarch_structure import lint_message, make_gate, variant_label
from genoarch_structure.contract import ResidueQuery
from genoarch_structure.gate import (
    NEXT_BY_CODE,
    OUT_OF_DOMAIN,
    STOP_REASON,
    STOP_STAGE,
    positions_label,
    site_stop_message,
    structure_label,
    structure_stop_message,
)

from ._helpers import FIXTURES

Q88 = [ResidueQuery(position=88, ref_aa="G", alt_aa="D")]
SPEC_ABSTAINED = json.loads((FIXTURES / "example_abstained.synthetic.json").read_text(encoding="utf-8"))["output"]["gate"]


def test_the_structure_stop_message_is_the_spec_text_with_the_spec_numbers():
    evidence = (
        "an experimental structure that covers residues 60 to 120; an ensemble or molecular-dynamics study of this region; "
        "functional evidence on the site itself"
    )
    text = structure_stop_message("SYNG2 p.Gly88Asp", "AlphaFold DB AF-P0SYN2-F1, version 6", "residue 88", 0.12, 0.04, 0.10, evidence)
    assert text == SPEC_ABSTAINED["message"]


def test_the_next_evidence_wording_for_a_low_confidence_model_is_the_spec_wording():
    gate = make_gate(
        "low_structural_confidence",
        subject="SYNG2 p.Gly88Asp",
        query=Q88,
        accession="P0SYN2",
        structure="AlphaFold DB AF-P0SYN2-F1, version 6",
        p=0.12,
        p_lower=0.04,
        alpha=0.10,
        window=(60, 120),
    )
    assert gate.message == SPEC_ABSTAINED["message"]
    assert [e.model_dump() for e in gate.next_evidence] == SPEC_ABSTAINED["next_evidence"]
    assert (gate.answered, gate.stopped_at, gate.reason, gate.detail_code) == (False, "structure", "below_threshold", "low_structural_confidence")


def test_the_site_stop_message_is_the_spec_text():
    text = site_stop_message(0.10, "X")
    assert text.startswith("No binding site reached the calibrated threshold for your error budget (0.90). Detected pockets are shown as candidates only")
    assert "about 60% of known sites within its top N+2 guesses, and cryptic pockets are invisible in one static structure. What would resolve it: X. " in text
    assert text.endswith("Research use only; not clinical advice.")


def test_a_missing_number_is_written_not_available_never_a_guess():
    text = structure_stop_message("S", "m", "residue 1", None, None, 0.10, "e")
    assert "is not available (conservative bound not available)" in text


def test_every_stop_has_reason_stage_message_and_the_notice_and_never_says_there_is_no_site():
    for code in list(STOP_REASON) + [OUT_OF_DOMAIN]:
        gate = make_gate(
            code, subject="SYNG1 p.Ala1Cys", query=Q88, accession="P0SYN1", structure="PDB entry 0SYN chain A", p=None, p_lower=None, alpha=0.1, window=(1, 9)
        )
        assert gate.answered is False and gate.message and not lint_message(gate.message)
        assert gate.reason == (OUT_OF_DOMAIN if code == OUT_OF_DOMAIN else STOP_REASON[code])
        assert gate.stopped_at == (STOP_STAGE.get(code) or "structure")
        assert "does not mean" in gate.message or "not evidence that none exists" in gate.message
        assert "What would resolve it:" in gate.message
        assert [e.kind for e in gate.next_evidence] == list(NEXT_BY_CODE[code])


def test_the_reason_table_is_the_spec_table():
    assert STOP_REASON == {
        "no_structure": "no_evidence_found",
        "coverage_gap_unpredictable": "sequence_too_long",
        "variant_residue_mismatch": "ambiguous_mapping",
        "low_structural_confidence": "below_threshold",
        "disordered_region": "below_threshold",
        "no_site_above_threshold": "no_evidence_found",
        "use_restricted_input": "licence_forbids",
    }
    assert STOP_STAGE["no_site_above_threshold"] == "site" and STOP_STAGE["no_structure"] == "structure"


def test_labels():
    assert variant_label(Q88) == "p.Gly88Asp"
    assert variant_label([ResidueQuery(position=5, ref_aa="K")]) == "Lys5"
    assert variant_label([ResidueQuery(position=5, ref_aa="K", alt_aa="E"), ResidueQuery(position=9, ref_aa="W", alt_aa="R")]) == "p.Lys5Glu, p.Trp9Arg"
    assert positions_label(Q88) == "residue 88" and positions_label([]) == "the target"
    assert positions_label([ResidueQuery(position=9, ref_aa="W"), ResidueQuery(position=5, ref_aa="K")]) == "residues 5, 9"
    assert structure_label("afdb", "AF-P0SYN2-F1@v6") == "AlphaFold DB AF-P0SYN2-F1, version 6"
    assert structure_label("pdb", "0SYN:A") == "PDB entry 0SYN chain A"
    assert structure_label("user_upload", "user_upload:x") == "your uploaded structure"
    assert structure_label("esmfold", "esmfold:run1") == "esmfold:run1"


def test_without_a_window_the_experimental_structure_item_names_the_residues():
    gate = make_gate("no_structure", subject="S", query=Q88, accession="P0SYN2", structure="x", p=None, p_lower=None, alpha=0.1, window=(None, None))
    assert gate.next_evidence[0].detail == "structure covering residue 88 of P0SYN2 (any method)"


def test_the_stand_in_lint_finds_clinical_or_design_wording_and_a_missing_notice():
    assert lint_message("This is a diagnosis. Research use only; not clinical advice.") == ["forbidden wording: 'diagnos'"]
    assert lint_message("Fine text.") == ["message does not end with the research-use notice"]
    assert lint_message("A pathogenic call and a treatment plan. Research use only; not clinical advice.")
    assert lint_message("Docking and screening were not run. Research use only; not clinical advice.") == []


def test_wording_for_an_unknown_stop_is_refused():
    from genoarch_structure.gate import other_stop_message

    with pytest.raises(ValueError):
        other_stop_message("made_up", "S", "residue 1", "")
