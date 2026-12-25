"""F1b composes with genoarch_prov: a question run can write its stage events to the hash-chained provenance log."""

from __future__ import annotations

import json
from collections import Counter

import pytest
from genoarch_entry import ReplayStepClient, run_question
from genoarch_prov import ProvenanceLog, verify_chain

from ._helpers import NOW_GATES, allowlist, valid_question

AT = "2026-12-25T10:00:00.000Z"


def _run(tmp_path, **kwargs):
    log = ProvenanceLog(tmp_path / "prov.jsonl")
    run = run_question(valid_question(), allowlist(), NOW_GATES, "owner", ReplayStepClient(), attestation_made=True, prov=log, at=AT, **kwargs)
    return run, log


def test_a_run_writes_one_started_event_fourteen_stage_events_and_one_finished_event(tmp_path):
    run, log = _run(tmp_path)
    kinds = Counter(e["kind"] for e in log.events())
    assert kinds == {"run_started": 1, "stage_succeeded": 3, "stage_denied": 1, "stage_skipped": 10, "run_finished": 1}
    assert verify_chain(log.path).ok and log.count == 16
    assert run.dossier is not None


def test_the_started_event_pins_the_allow_list_and_the_finished_event_carries_the_dossier_digest(tmp_path):
    run, log = _run(tmp_path)
    events = log.events()
    assert events[0]["detail"]["allowlist_version"] == "al-1" and events[0]["detail"]["allowlist_digest"] == allowlist().digest
    assert events[-1]["detail"]["dossier_digest"] == run.dossier["dossier_digest"]
    denied = [e for e in events if e["kind"] == "stage_denied"][0]
    assert denied["stage"] == "s11" and denied["detail"] == {"code": "GOV_USE_NOT_PERMITTED"}


def test_the_log_holds_no_patient_or_case_field_and_the_run_id_comes_from_the_question_id(tmp_path):
    _, log = _run(tmp_path)
    text = log.path.read_text(encoding="utf-8")
    assert "case_id" not in text and "case_synth" not in text
    assert {json.loads(line)["run_id"] for line in text.splitlines()} == {"run_synth00001"}


def test_a_provenance_log_needs_an_injected_time(tmp_path):
    log = ProvenanceLog(tmp_path / "prov.jsonl")
    with pytest.raises(ValueError):
        run_question(valid_question(), allowlist(), NOW_GATES, "owner", ReplayStepClient(), attestation_made=True, prov=log)
    assert log.count == 0


def test_a_refused_question_writes_no_event(tmp_path):
    log = ProvenanceLog(tmp_path / "prov.jsonl")
    q = valid_question()
    q["variants"] = []
    run = run_question(q, allowlist(), NOW_GATES, "owner", ReplayStepClient(), attestation_made=True, prov=log, at=AT)
    assert run.refused == "QS_VARIANT_R1" and log.count == 0
