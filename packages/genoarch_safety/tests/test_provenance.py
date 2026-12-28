"""Provenance: the run writes a verifiable event chain with codes and hashes only, and the StageResult envelope carries the pins and never abstains."""

from __future__ import annotations

import json

import pytest
from genoarch_prov import ProvenanceLog, read_events, verify_chain
from genoarch_safety import STAGE_NAME, STAGE_VERSION, ReplayReader, screen, to_stage_result
from genoarch_safety.fixtures import build_worked_example_fixtures
from genoarch_schema import DeterminismClass

from .helpers import CLOCK, example_input, reader_for, worked_result

RUN_ID = "run-s14-0001"
ALLOWED_DETAIL_KEYS = {"source", "status", "reason_code", "request_key", "content_hash", "subjects", "flags"}


def logged_run(tmp_path):
    inp = example_input()
    log = ProvenanceLog(tmp_path / "s14.jsonl")
    result = screen(inp, reader_for(build_worked_example_fixtures(inp)), clock=CLOCK, sink=log.append, run_id=RUN_ID)
    return inp, log, result


def test_a_logged_run_writes_start_one_call_event_per_source_read_and_success(tmp_path):
    inp, log, result = logged_run(tmp_path)
    events = read_events(log.path)
    kinds = [e["kind"] for e in events]
    assert kinds[0] == "stage_started" and kinds[-1] == "stage_succeeded" and kinds.count("resource_called") == len(result.calls)
    assert all(e["run_id"] == RUN_ID and e["stage"] == STAGE_NAME for e in events)
    assert events[0]["activity"] == f"stage:{STAGE_NAME}@{STAGE_VERSION}" and events[-1]["detail"]["flags"] == sum(len(o.flags) for o in result.outputs)
    assert verify_chain(log.path).ok


def test_the_event_log_carries_codes_and_hashes_only_never_the_case_the_subject_or_the_statement(tmp_path):
    inp, log, result = logged_run(tmp_path)
    text = log.path.read_text(encoding="utf-8")
    assert inp.case_id not in text
    for subject in inp.subjects:
        assert subject.name not in text
    for out in result.outputs:
        for flag in out.flags:
            assert flag.statement not in text and (flag.source.record_id is None or flag.source.record_id not in text)
    for event in read_events(log.path):
        assert set(event.get("detail", {})) <= ALLOWED_DETAIL_KEYS
    assert "boxed" not in text.lower() and "SYNTHAMIDE" not in text


def test_a_tampered_log_fails_verification(tmp_path):
    _, log, _ = logged_run(tmp_path)
    lines = log.path.read_text(encoding="utf-8").splitlines()
    event = json.loads(lines[1])
    event["detail"]["status"] = "ASSESSED" if event["detail"].get("status") != "ASSESSED" else "NOT_ASSESSED_ERROR"
    lines[1] = json.dumps(event, sort_keys=True, separators=(",", ":"))
    log.path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert not verify_chain(log.path).ok


def test_the_logged_run_gives_the_same_outputs_as_the_unlogged_run(tmp_path):
    _, _, result = logged_run(tmp_path)
    assert [o.to_dict() for o in result.outputs] == [o.to_dict() for o in worked_result().outputs]


def test_a_sink_needs_a_run_id_and_a_clock(tmp_path):
    inp = example_input()
    log = ProvenanceLog(tmp_path / "x.jsonl")
    reader = ReplayReader.__new__(ReplayReader)
    with pytest.raises(ValueError):
        screen(inp, reader, sink=log.append)
    with pytest.raises(ValueError):
        screen(inp, reader, sink=log.append, clock=CLOCK)
    assert not log.path.exists()


def test_the_stage_result_wraps_the_outputs_with_a_verifying_hash_and_never_abstains():
    inp, result = example_input(), worked_result()
    envelope = to_stage_result(inp, result)
    assert envelope.stage == STAGE_NAME and envelope.version == STAGE_VERSION and envelope.determinism_class == DeterminismClass.EXACT
    assert envelope.abstained is False and envelope.abstention is None and envelope.verify_output_hash()
    assert envelope.payload["outputs"] == [o.to_dict() for o in result.outputs]
    assert len(envelope.provenance) >= 4 and [p.pin_id for p in envelope.provenance] == sorted(p.pin_id for p in envelope.provenance)
    assert {p.resource_id for p in envelope.provenance} >= {"s14_open_targets_platform", "s14_openfda", "s14_clinicaltrials_gov"}


def test_the_input_hash_ignores_the_case_id_and_follows_the_question():
    inp = example_input()
    base = to_stage_result(inp, worked_result()).input_hash
    other = inp.model_copy(update={"case_id": "SYNTH-CASE-9999"})
    assert to_stage_result(other, worked_result()).input_hash == base
    changed = inp.model_copy(update={"as_of": "2026-06-30"})
    assert to_stage_result(changed, worked_result()).input_hash != base


def test_the_envelope_is_the_same_on_a_second_run():
    inp = example_input()
    first = to_stage_result(inp, worked_result())
    second = to_stage_result(inp, screen(inp, reader_for(list(reversed(build_worked_example_fixtures(inp))))))
    assert first.output_hash == second.output_hash and first.input_hash == second.input_hash
