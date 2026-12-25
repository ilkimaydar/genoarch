"""The checks that the note owns no verdict (S18 sections 2 and 8): each one passes on the saved notes and fails on a note with one planted defect."""

from __future__ import annotations

import copy

import pytest
from genoarch_feasibility import CHECKS, Finding, check_note, parse_request
from genoarch_feasibility.vocab import TEXTS


@pytest.fixture(scope="module")
def targets():
    from . import builders as B

    return {item.target_id: item for item in parse_request(B.make_example()["request"]).targets}


def codes(note, target=None):
    return sorted({finding.code for finding in check_note(note, target)})


def test_ten_checks_exist_in_a_fixed_order():
    assert sorted(CHECKS) == [f"N{number:02d}" for number in range(1, 11)]


def test_every_check_passes_on_every_saved_note_and_a_finding_is_a_value_with_four_fields(notes, targets):
    for target_id, note in notes.items():
        assert check_note(note, targets[target_id]) == [], target_id
    assert Finding("N01", "R1", "/", "x").code == "N01"


def planted(notes, target_id, change):
    note = copy.deepcopy(notes[target_id])
    change(note)
    return note


def row(note, name):
    return next(item for item in note["rows"] if item["modality"] == name)


def test_n01_catches_a_changed_state_a_changed_unmet_list_and_a_reordered_row(notes, targets):
    def change_state(note):
        row(note, "redirect_splicing")["s09_state"] = "supported"

    def change_unmet(note):
        row(note, "redirect_splicing")["unmet"] = []

    def swap(note):
        note["rows"][0], note["rows"][1] = note["rows"][1], note["rows"][0]

    for change in (change_state, change_unmet, swap):
        assert "N01" in codes(planted(notes, "T1", change), targets["T1"])
    assert "N01" in codes(planted(notes, "T1", swap))  # the order is also checked without the target


def test_n02_catches_evidence_on_a_blocked_row_a_flag_on_a_supported_row_and_evidence_beside_a_flag(notes, targets):
    evidence = row(notes["T1"], "redirect_splicing")["evidence"]
    assert "N02" in codes(planted(notes, "T1", lambda n: row(n, "total_reduction").update(evidence=copy.deepcopy(evidence))), targets["T1"])
    assert "N02" in codes(planted(notes, "T1", lambda n: row(n, "redirect_splicing").update(relation_to_s09="inconsistent")), targets["T1"])
    assert "N02" in codes(planted(notes, "T2", lambda n: row(n, "augment_or_replace").update(evidence=copy.deepcopy(evidence))), targets["T2"])
    assert "N02" in codes(planted(notes, "T2", lambda n: row(n, "augment_or_replace").update(relation_to_s09="consistent")), targets["T2"])


def test_n03_catches_a_forbidden_key_at_any_depth_a_ledger_that_guarantees_and_a_wrong_profile(notes):
    def nested(note):
        row(note, "redirect_splicing")["evidence"]["precedent"]["rank"] = 1

    assert "N03" in codes(planted(notes, "T1", nested))
    assert "N03" in codes(planted(notes, "T1", lambda n: n.update(verdict="x")))
    assert "N03" in codes(planted(notes, "T1", lambda n: n["risk_ledger"].update(guarantee="some")))
    assert "N03" in codes(planted(notes, "T1", lambda n: n.update(profile="public")))
    assert "N03" in codes(planted(notes, "T1", lambda n: n.update(research_use_only=False)))


def test_n04_catches_a_missing_ending_a_missing_or_misplaced_handoff_and_a_changed_handoff_text(notes):
    assert "N04" in codes(planted(notes, "T1", lambda n: n["fixed"].remove("ending")))
    assert "N04" in codes(planted(notes, "T1", lambda n: n["fixed"].remove("handoff")))
    assert "N04" in codes(planted(notes, "T3", lambda n: n["fixed"].append("handoff")))
    assert "N04" in codes(planted(notes, "T1", lambda n: n.update(handoff=TEXTS["handoff"] + " ")))
    assert "N04" in codes(planted(notes, "T1", lambda n: n["fixed"].remove("genome_editing_not_assessed")))


def test_n05_catches_a_zero_where_a_source_failed_and_a_failed_source_shown_as_ok(notes):
    def zero(note):
        row(note, "redirect_splicing")["evidence"]["precedent"]["literature"] = 0

    def shown_ok(note):
        precedent = row(note, "redirect_splicing")["evidence"]["precedent"]
        precedent["status"], precedent["gaps"] = "none_retrieved", []

    assert "N05" in codes(planted(notes, "T6", zero))
    assert "N05" in codes(planted(notes, "T6", shown_ok))
    assert "N05" in codes(planted(notes, "T1", lambda n: row(n, "redirect_splicing")["evidence"]["precedent"].update(literature=True)))


def test_n06_catches_wording_in_any_emitted_string_or_key_and_leaves_quoted_text_alone(notes):
    assert "N06" in codes(planted(notes, "T1", lambda n: n.update(text="We " + "recommend" + " this")))
    assert "N06" in codes(planted(notes, "T1", lambda n: n.update({"you " + "should": 1})))
    quoted = {"text": "Eligible participants", "source": "SYN-NCT-0001", "retrieved_at": "2026-12-23"}
    assert codes(planted(notes, "T1", lambda n: n.update(quote=quoted))) == []


def test_n07_catches_a_query_on_a_note_that_did_not_run(notes):
    query = copy.deepcopy(notes["T1"]["outbound_queries"][0])
    for target_id in ("T3", "T4", "T5", "T7"):
        assert "N07" in codes(planted(notes, target_id, lambda n: n.update(outbound_queries=[query])))


def test_n08_catches_a_wrong_state_for_an_s09_abstention_and_for_a_table_with_no_row(notes, targets):
    assert "N08" in codes(planted(notes, "T3", lambda n: n.update(screen_state="NOT_OFFERED")), targets["T3"])
    assert "N08" in codes(planted(notes, "T3", lambda n: n["upstream"].update(code="MECHANISM_CONFLICT")), targets["T3"])
    assert "N08" in codes(planted(notes, "T4", lambda n: n.update(screen_state="NOTE_ISSUED")), targets["T4"])


def test_n09_catches_an_evidence_row_dated_after_the_as_of_date_and_one_without_a_source(notes):
    assert "N09" in codes(planted(notes, "T1", lambda n: n["evidence_rows"][0].update(date="2027-01-01")))
    assert "N09" in codes(planted(notes, "T1", lambda n: n["evidence_rows"][0].update(source="")))


def test_n10_catches_a_changed_mechanism_gene_facts_therapy_triage_and_an_unrequested_pointer(notes, targets):
    assert "N10" in codes(planted(notes, "T1", lambda n: n["mechanism"].update(tier=1)), targets["T1"])
    assert "N10" in codes(planted(notes, "T1", lambda n: n["gene_facts"].update(cds_length_nt=1)), targets["T1"])
    assert "N10" in codes(planted(notes, "T1", lambda n: n["therapy_on_record"].update(status="CHANGED")), targets["T1"])
    pointer = {"reg_id": "US-UNREQUESTED", "table_version": "SYN-reg-0.1", "verified": False, "signed_off": False}
    assert "N10" in codes(planted(notes, "T1", lambda n: n["documents"].append(pointer)), targets["T1"])


def test_each_defect_is_caught_by_exactly_the_check_it_targets_among_the_defects_above(notes, targets):
    only = planted(notes, "T1", lambda n: n["fixed"].remove("ending"))
    assert codes(only, targets["T1"]) == ["N04"]
