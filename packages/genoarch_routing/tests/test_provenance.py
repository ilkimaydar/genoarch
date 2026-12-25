"""One refusal event per ABSTAINED or DENIED output, closed tokens only (SB7 section 8, V04 SG-3), appended to genoarch_prov's hash-chained log."""

from __future__ import annotations

import json

import pytest
from genoarch_prov import ProvenanceLog
from genoarch_routing import RoutingError, build_deposit_package, envelope, log_refusal, make_abstention, refusal_event, seal
from genoarch_routing.provenance import STAGE

from ._helpers import ON, SB7, load_clean

AT = "2026-12-23T12:00:00Z"


def denied_output():
    inp = load_clean(SB7, "8d_input.synthetic.json")
    inp["consent"] = dict(inp["consent"], revoked_at="2026-12-10T09:30:00Z")
    return build_deposit_package(inp, on=ON)["output"]


def test_a_denial_becomes_one_stage_denied_event_with_the_reason_and_the_hash_but_no_message():
    out = denied_output()
    event = refusal_event(out, run_id="run_x", at=AT)
    assert event == {
        "kind": "stage_denied",
        "run_id": "run_x",
        "at": AT,
        "stage": STAGE,
        "output_hash": out["output_hash"][len("sha256:") :],
        "detail": {"reason": "consent_missing", "resolves_with": "new_attestation"},
    }
    assert STAGE == "unsolved_case_routing" and "No live deposit attestation" not in json.dumps(event)


def test_an_abstention_becomes_a_stage_abstained_event():
    out = seal(envelope("ABSTAINED", abstention=make_abstention("no_baseline_run"), proposals=[]))
    event = refusal_event(out, run_id="run_x", at=AT)
    assert event["kind"] == "stage_abstained" and event["detail"]["reason"] == "no_baseline_run"


def test_an_answer_or_a_skip_leaves_no_event():
    assert refusal_event(seal(envelope("ANSWERED")), run_id="run_x", at=AT) is None
    assert refusal_event(seal(envelope("SKIPPED")), run_id="run_x", at=AT) is None


def test_a_refusal_without_an_abstention_or_a_seal_is_an_error():
    with pytest.raises(RoutingError):
        refusal_event({"status": "DENIED", "output_hash": "sha256:" + "0" * 64}, run_id="run_x", at=AT)
    with pytest.raises(RoutingError):
        refusal_event({"status": "DENIED", "abstention": {"reason": "consent_missing"}, "output_hash": "not sealed"}, run_id="run_x", at=AT)


def test_the_event_is_appended_to_a_chained_log_and_carries_no_case_id(tmp_path):
    log = ProvenanceLog(tmp_path / "prov.jsonl")
    stored = log_refusal(log, denied_output(), run_id="run_x", at=AT)
    assert stored["kind"] == "stage_denied" and stored["seq"] == 1 and stored["stage"] == STAGE and log.count == 1
    second = log_refusal(log, denied_output(), run_id="run_x", at="2026-12-23T12:00:01Z")
    assert second["seq"] == 2 and second["prev_hash"] == stored["hash"]
    text = (tmp_path / "prov.jsonl").read_text(encoding="utf-8")
    assert "SYN-0001" not in text and "run_SYN_0001_R1" not in text
    assert log_refusal(log, seal(envelope("ANSWERED")), run_id="run_x", at=AT) is None and log.count == 2
