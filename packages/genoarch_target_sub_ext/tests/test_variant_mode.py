"""SB9-16: variant mode (built, OFF until OD-014 (b)) and the assessor session record (OWNER OD-014; DEFAULT_ASSUMED).
The platform never sets `assessed` itself."""

from __future__ import annotations

import pytest
from genoarch_target.models import Variant
from genoarch_target.s9c_criteria import CriteriaTable
from genoarch_target_sub_ext.settings import CHOICE_LABEL, DEFAULT_LABEL, DEFAULT_SETTINGS
from genoarch_target_sub_ext.signoff import share_gate
from genoarch_target_sub_ext.variant_mode import (
    AssessorSession,
    VariantRelease,
    build_variant_block,
    criteria_state_for_share,
    merge_session,
    release_problems,
    variant_mode_gate,
)

from ._helpers import example_doc, report

OPEN = DEFAULT_SETTINGS.with_values(od_014="b")
REAL_RELEASE = VariantRelease("OD-014", "REF-COUNSEL-1", "REF-CONFIRM-1")  # not drill references: stands for a person's record that a caller would pass
EXPECTED_EVENT_KEYS = {"event", "code", "run_ref", "at"}


def _table() -> CriteriaTable:
    return CriteriaTable(**example_doc()["criteria_table_first"])


def _variant() -> Variant:
    return Variant(**example_doc()["oligo"]["variants"][0])


def _block(gate):
    oligo = example_doc()["oligo"]
    return build_variant_block(gate=gate, table=_table(), variant=_variant(), mech_set=oligo["mech_set"], hi_state=oligo["hi_state"], as_of="2026-12-20")


def _session(ref: str = "REF-ASSESSOR-1") -> AssessorSession:
    return AssessorSession("SYNTH-SESSION-0001", "assessor", ref, "2026-12-25", "manual", "none", "SYN-1")


def test_under_the_default_variant_mode_is_refused_class_mode_runs_and_one_audit_event_is_written():
    gate = variant_mode_gate("variant", None)
    assert gate["mode"] == "class" and gate["requested_mode"] == "variant"
    assert gate["flags"] == ["S09C-CLASS_MODE", "S09C-REFUSE-VARIANT_MODE"]
    assert len(gate["events"]) == 1 and set(gate["events"][0]) == EXPECTED_EVENT_KEYS  # no free text in the event
    assert gate["events"][0]["code"] == "S09C-REFUSE-VARIANT_MODE"
    assert "OD-014 option (b) is not chosen" in gate["reasons"] and "no release record" in gate["reasons"]
    assert gate["assumptions"][0]["label"] == DEFAULT_LABEL and gate["assumptions"][0]["decision"] == "OD-014"


def test_class_mode_asked_for_runs_without_an_event_or_a_refusal():
    gate = variant_mode_gate("class", None)
    assert (gate["mode"], gate["flags"], gate["events"], gate["reasons"]) == ("class", ["S09C-CLASS_MODE"], [], [])


def test_an_unknown_mode_is_refused():
    with pytest.raises(ValueError):
        variant_mode_gate("both", None)


def test_variant_mode_opens_only_with_the_choice_b_and_a_complete_real_release_record():
    refused = {
        "choice a, real release": variant_mode_gate("variant", REAL_RELEASE),
        "choice b, no release": variant_mode_gate("variant", None, OPEN),
        "choice b, drill references": variant_mode_gate("variant", VariantRelease("OD-014", "SYNTH-COUNSEL-1", "SYNTH-REVIEW-1"), OPEN),
        "choice b, another decision": variant_mode_gate("variant", VariantRelease("OD-999", "REF-COUNSEL-1", "REF-CONFIRM-1"), OPEN),
        "choice b, empty counsel": variant_mode_gate("variant", VariantRelease("OD-014", "", "REF-CONFIRM-1"), OPEN),
    }
    for name, gate in refused.items():
        assert gate["mode"] == "class" and len(gate["events"]) == 1, name
    gate = variant_mode_gate("variant", REAL_RELEASE, OPEN)
    assert gate["mode"] == "variant" and gate["events"] == [] and gate["flags"] == [] and gate["reasons"] == []
    assert gate["variant_release"] == {"od": "OD-014", "counsel_ref": "REF-COUNSEL-1", "confirmed_by": "REF-CONFIRM-1"}
    assert gate["assumptions"][0]["label"] == CHOICE_LABEL  # the opening rests on a caller's value, and the label says so


def test_the_release_problems_name_the_field_and_never_its_value():
    problems = release_problems(VariantRelease("OD-014", "SYNTH-COUNSEL-9", ""))
    assert problems == ["counsel_ref is a drill reference", "confirmed_by is empty"]
    assert "SYNTH-COUNSEL-9" not in " ".join(problems) and release_problems(REAL_RELEASE) == [] and release_problems(None) == ["no release record"]


def test_a_variant_block_is_built_only_when_the_gate_opened_variant_mode_and_the_as_of_date_is_allowed():
    assert _block(variant_mode_gate("variant", None)) is None
    gate = variant_mode_gate("variant", REAL_RELEASE, OPEN)
    oligo = example_doc()["oligo"]
    too_early = build_variant_block(gate=gate, table=_table(), variant=_variant(), mech_set=oligo["mech_set"], hi_state=oligo["hi_state"], as_of="2025-03-24")
    assert too_early is None


def test_a_variant_block_is_a_prefill_for_the_internal_profile_and_never_reaches_met_or_assessed():
    block = _block(variant_mode_gate("variant", REAL_RELEASE, OPEN))
    assert (block["mode"], block["state"], block["assessor"], block["share_profiles"]) == ("variant", "prefill", None, ["internal"])
    assert block["note_id"] == "criteria_scope_note" and block["variant_ref"] == _variant().id and block["variant_release"]["od"] == "OD-014"
    assert {a["approach"] for a in block["approaches"]} == {"splice_correction", "exon_skipping", "rna_knockdown"}
    assert all(a["category"] != "met" for a in block["approaches"])
    assert criteria_state_for_share(block) == "prefill"


def test_the_session_holds_a_persons_answers_and_never_fills_one_in():
    session = _session()
    session.answer("SYN-SC3", "met")
    session.set_functional("splice_correction", "none")
    record = session.submit()
    assert record["criteria"] == {"SYN-SC3": "met"} and record["functional_evidence"] == {"splice_correction": "none"}
    assert (record["role"], record["ref"], record["date"], record["tool"], record["criteria_version"]) == (
        "assessor",
        "REF-ASSESSOR-1",
        "2026-12-25",
        "manual",
        "SYN-1",
    )
    assert session.state == "submitted"
    with pytest.raises(ValueError, match="closed"):
        session.answer("SYN-ES3", "met")
    with pytest.raises(ValueError, match="closed"):
        session.set_functional("exon_skipping", "none")


def test_the_session_refuses_what_the_closed_lists_do_not_allow():
    with pytest.raises(ValueError, match="tool"):
        AssessorSession("S", "assessor", "REF-1", "2026-12-25", "calculator_of_my_own", "1", "SYN-1")
    with pytest.raises(ValueError, match="required"):
        AssessorSession("S", "", "REF-1", "2026-12-25", "manual", "1", "SYN-1")
    with pytest.raises(ValueError, match="required"):
        AssessorSession("S", "assessor", "REF-1", "2026-12-25", "manual", "", "SYN-1")
    session = _session()
    with pytest.raises(ValueError, match="met or not_met"):
        session.answer("SYN-SC3", "probably")
    with pytest.raises(ValueError, match="functional evidence"):
        session.set_functional("exon_skipping", "unclear")
    with pytest.raises(ValueError, match="functional evidence"):
        session.set_functional("gene_replacement", "none")


def test_a_real_record_makes_the_block_assessed_and_a_drill_record_stays_drill_only_and_not_shareable():
    block = _block(variant_mode_gate("variant", REAL_RELEASE, OPEN))
    table = _table()
    answers = [r.id for rows in table.approaches.values() for r in rows if r.kind == "assessor_only"]
    real = _session()
    drill = _session("SYNTH-REVIEW-0003")
    for session in (real, drill):
        for criterion in answers:
            session.answer(criterion, "met")
    merged_real, merged_drill = merge_session(block, real, table), merge_session(block, drill, table)
    assert merged_real["state"] == "assessed" and "drill_only" not in merged_real
    assert merged_drill["drill_only"] is True and criteria_state_for_share(merged_drill) == "drill"
    assert share_gate("partner_share", table=None, criteria_state=criteria_state_for_share(merged_drill))["allowed"] is False
    assert block["state"] == "prefill"  # the merge returns a new block; the prefill block itself is not changed


def test_the_worked_example_reports_the_default_refusal_and_the_drill_outcome():
    out = example_doc()
    assert out["oligo"]["mech_set"] == ["LoF"]
    section = report()["variant_mode"]
    assert section["default_gate"]["mode"] == "class" and len(section["default_gate"]["events"]) == 1
    assert section["drill_release_gate"]["mode"] == "class" and section["drill_merge"]["drill_only"] is True
    assert section["share_after_drill"]["allowed"] is False
