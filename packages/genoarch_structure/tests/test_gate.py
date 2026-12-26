"""Task 10: the two exact messages of spec section 5, the wording of the other stops, next evidence and the research-use notice."""

import json

import pytest
from genoarch_structure import lint_message, make_gate, variant_label
from genoarch_structure.calibration import CalibratorRegistry
from genoarch_structure.contract import ResidueQuery
from genoarch_structure.gate import (
    NEXT_BY_CODE,
    OUT_OF_DOMAIN,
    STOP_REASON,
    STOP_STAGE,
    calibration_word,
    positions_label,
    site_stop_message,
    structure_label,
    structure_stop_message,
)
from genoarch_structure.harness import load_case, run_case
from genoarch_structure.pipeline import run_s10

from ._helpers import EXAMPLES, FIXTURES, afdb, evidence, make_input, pdb, query, registry, row

Q88 = [ResidueQuery(position=88, ref_aa="G", alt_aa="D")]
SPEC_ABSTAINED = json.loads((FIXTURES / "example_abstained.synthetic.json").read_text(encoding="utf-8"))["output"]["gate"]


def test_the_structure_stop_message_is_the_spec_text_with_the_spec_numbers():
    evidence = (
        "an experimental structure that covers residues 60 to 120; an ensemble or molecular-dynamics study of this region; "
        "functional evidence on the site itself"
    )
    model = "AlphaFold DB AF-P0SYN2-F1, version 6"
    text = structure_stop_message("SYNG2 p.Gly88Asp", model, "residue 88", 0.12, 0.04, 0.10, evidence, calibration_id="SYN-CAL-PLDDT-0")
    assert text == SPEC_ABSTAINED["message"]  # the fixture names the calibrator SYN-CAL-PLDDT-0, so the spec word calibrated stands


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
        calibration_id="SYN-CAL-PLDDT-0",  # the spec example names this calibrator, so the spec word calibrated stands (SCOPE03-003)
    )
    assert gate.message == SPEC_ABSTAINED["message"]
    assert [e.model_dump() for e in gate.next_evidence] == SPEC_ABSTAINED["next_evidence"]
    assert (gate.answered, gate.stopped_at, gate.reason, gate.detail_code) == (False, "structure", "below_threshold", "low_structural_confidence")


def test_the_site_stop_message_is_the_spec_text():
    text = site_stop_message(0.10, "X", "SYN-CAL-SITE-0")
    assert text.startswith("No binding site reached the calibrated threshold for your error budget (0.90). Detected pockets are shown as candidates only")
    assert "about 60% of known sites within its top N+2 guesses (a third-party figure, UNVERIFIED here), " in text
    assert "and cryptic pockets are invisible in one static structure. " in text
    assert "What would resolve it: X. " in text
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


# SCOPE03-003: the word "calibrated" is printed only when the input names a calibration id (the viewer's rule); no calibration on real data was done (README).
def test_calibration_word_needs_a_named_calibration_id():
    assert calibration_word("SYN-CAL-PLDDT-0") == "calibrated"
    for none in (None, "", "   ", "\t\n"):
        assert calibration_word(none) == "uncalibrated", repr(none)


def test_both_stop_messages_say_calibrated_with_a_named_calibrator_and_uncalibrated_without_one_and_keep_every_other_word():
    named = structure_stop_message("S", "m", "residue 1", 0.12, 0.04, 0.10, "e", calibration_id="SYN-CAL-PLDDT-0")
    assert "the calibrated chance that the local backbone is correct is 0.12 (conservative bound 0.04)" in named
    site = site_stop_message(0.10, "e", "SYN-CAL-SITE-0")
    assert "No binding site reached the calibrated threshold for your error budget (0.90)." in site
    for none in (None, "", "  "):
        bare = structure_stop_message("S", "m", "residue 1", 0.12, 0.04, 0.10, "e", calibration_id=none)
        assert "the uncalibrated chance that the local backbone is correct is 0.12 (conservative bound 0.04)" in bare and "the calibrated chance" not in bare
        assert bare == named.replace("the calibrated chance", "the uncalibrated chance")
        bare_site = site_stop_message(0.10, "e", none)
        assert "No binding site reached the uncalibrated threshold for your error budget (0.90)." in bare_site and "the calibrated threshold" not in bare_site
        assert bare_site == site.replace("the calibrated threshold", "the uncalibrated threshold")
    assert site_stop_message(0.10, "e") == site.replace("the calibrated threshold", "the uncalibrated threshold")  # the default is the conservative word
    assert structure_stop_message("S", "m", "residue 1", 0.12, 0.04, 0.10, "e") == named.replace("the calibrated chance", "the uncalibrated chance")


def test_make_gate_hands_the_calibration_id_to_the_structure_and_the_site_message():
    for code, noun in (("low_structural_confidence", "chance"), ("disordered_region", "chance"), ("no_site_above_threshold", "threshold")):
        args = dict(subject="SYNG1", query=Q88, accession="P0SYN1", structure="x", p=0.1, p_lower=0.0, alpha=0.1, window=(70, 80))
        assert f"the calibrated {noun}" in make_gate(code, calibration_id="SYN-CAL-X", **args).message, code
        assert f"the uncalibrated {noun}" in make_gate(code, **args).message, code


def test_the_pipeline_prints_calibrated_only_for_a_run_that_used_a_calibrator():
    low = evidence(afdb_candidates=[afdb(plddt=lambda i: 30.0)])
    named = run_s10(make_input([query(75)]), low, registry()).output  # the calibrator SYN-CAL-PLDDT-0 produced p
    assert named.structure.confidence.calibration_id and "the calibrated chance that the local backbone is correct is" in named.gate.message
    bare = run_s10(make_input([query(75)]), low, CalibratorRegistry()).output  # no calibrator: p and the id are None
    assert bare.structure.confidence.calibration_id is None
    assert "the uncalibrated chance that the local backbone is correct is not available" in bare.gate.message
    # no detector pocket was supplied, so no site names a calibrator
    no_pockets = run_s10(make_input([query(75)]), evidence(pdb_candidates=[pdb(rows=[row(75)])]), registry()).output
    assert no_pockets.gate.detail_code == "no_site_above_threshold" and no_pockets.sites == []
    assert "No binding site reached the uncalibrated threshold for your error budget (0.90)." in no_pockets.gate.message
    case05 = run_case(load_case(EXAMPLES / "case05_stop_no_site_above_threshold.synthetic.json")).output  # a detector pocket calibrated by SYN-CAL-SITE-0
    assert [s.calibration_id for s in case05.sites] == ["SYN-CAL-SITE-0"] and case05.gate.detail_code == "no_site_above_threshold"
    assert case05.gate.message.startswith("No binding site reached the calibrated threshold for your error budget (0.90).")


# SCOPE03-013: the 60% figure comes from a third-party benchmark and this package holds no source id for it, so the message marks it UNVERIFIED.
def test_the_benchmark_figure_in_the_site_stop_message_is_marked_unverified_and_the_missing_pocket_sentence_stays():
    for calibration_id in (None, "SYN-CAL-SITE-0"):
        text = site_stop_message(0.10, "X", calibration_id)
        assert "A missing pocket is not evidence that none exists: the best detector setting in the LIGYSIS benchmark found about 60% of known sites" in text
        assert "within its top N+2 guesses (a third-party figure, UNVERIFIED here), and cryptic pockets are invisible in one static structure." in text
    gate = make_gate("no_site_above_threshold", subject="S", query=Q88, accession="P0SYN1", structure="x", p=None, p_lower=None, alpha=0.1, window=(None, None))
    assert gate.message.count("UNVERIFIED") == 1 and "about 60%" in gate.message

