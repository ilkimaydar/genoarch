"""Provenance events written through genoarch_prov (composed by import): one per note, metadata only, a verifiable chain."""

from __future__ import annotations

import json

from genoarch_feasibility import append_run, note_digest
from genoarch_feasibility.provenance import STAGE_NAME
from genoarch_prov import ProvenanceLog, read_events, verify_chain

from . import builders as B

AT = "2026-12-25T00:00:00Z"


def test_one_event_per_note_with_the_kind_of_its_block_status_and_a_valid_chain(tmp_path, example_run):
    result = example_run[0]
    log = ProvenanceLog(tmp_path / "events.jsonl")
    written = append_run(log, result, run_id=B.RUN_ID, at=AT)
    assert len(written) == 7 and verify_chain(tmp_path / "events.jsonl").ok and log.count == 7
    kinds = [event["kind"] for event in written]
    assert kinds == ["stage_succeeded", "stage_succeeded", "stage_skipped", "stage_succeeded", "stage_abstained", "stage_succeeded", "stage_abstained"]
    assert all(event["stage"] == STAGE_NAME for event in written)


def test_the_output_hash_is_the_notes_digest_and_changes_with_the_note(tmp_path, example_run):
    result = example_run[0]
    written = append_run(ProvenanceLog(tmp_path / "events.jsonl"), result, run_id=B.RUN_ID, at=AT)
    assert [event["output_hash"] for event in written] == [note_digest(note) for note in result.notes]
    assert len({event["output_hash"] for event in written}) == 7


def test_event_detail_is_metadata_only_and_a_refusal_names_its_audit_action(tmp_path, example_run):
    written = append_run(ProvenanceLog(tmp_path / "events.jsonl"), example_run[0], run_id=B.RUN_ID, at=AT)
    details = {event["detail"]["target_id"]: event["detail"] for event in written}
    assert details["T7"] == {
        "screen_state": "REFUSED",
        "target_id": "T7",
        "code": "S18-REFUSE-ADMISSION",
        "rule_id": "s09_unbound",
        "audit_action": "scope_guard.deny",
    }
    assert details["T3"] == {"screen_state": "SKIPPED", "target_id": "T3", "code": "MECHANISM_UNKNOWN"}
    assert details["T5"]["code"] == "NO_TISSUE" and set(details["T1"]) == {"screen_state", "target_id"}
    text = json.dumps(written)
    assert "SYN_G" not in text and "SYN-PM" not in text, "no gene, disease or record text goes into the log"


def test_the_log_can_be_reopened_and_read_back(tmp_path, example_run):
    path = tmp_path / "events.jsonl"
    append_run(ProvenanceLog(path), example_run[0], run_id=B.RUN_ID, at=AT)
    reopened = ProvenanceLog(path)
    assert reopened.count == 7 and len(list(read_events(path))) == 7
