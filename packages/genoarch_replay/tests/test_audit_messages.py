"""Audit events and message text (acceptance tests G01 to G04) and the scope guard on every sentence this package can say."""
from __future__ import annotations

import copy
import json
import re

import pytest
from genoarch_dag import GateDecision
from genoarch_replay import (
    AUDIT_ACTIONS,
    FOOTER,
    AdmissionContext,
    AuditRejected,
    CohortLedger,
    CohortQueue,
    ReplayGate,
    ReplayRequest,
    admit,
    check_event,
    drive,
    lint_message,
    make_event,
    render,
    verify_record,
)
from genoarch_replay.audit import DETAIL_KEYS, OUTCOMES
from genoarch_replay.catalogue import SYNTHETIC_CATALOGUE
from genoarch_replay.messages import COHORT_REFUSALS, F5_OWNED, SX2_OWNED, TEMPLATES, ceil2, fmt_int
from genoarch_replay.queue import QueueError
from genoarch_replay.synthetic import (
    SYNTHETIC_ROOT_SEED,
    WORKED_EXAMPLE_PLANTED,
    PlantedExecutor,
    RefusingTransport,
    build_registry,
    synthetic_manifest,
)

from ._helpers import FIXTURES, LABELS, load_json, sealed_run, stage_of

FIXTURE_EVENTS = [json.loads(line) for line in (FIXTURES / "audit_events.synthetic.jsonl").read_text(encoding="utf-8").splitlines()]
CTX = AdmissionContext("lab", LABELS, 20000, sg4_passed=True)


def without_seq(event):
    return {k: v for k, v in event.items() if k != "seq"}


def test_g01_every_fixture_event_has_a_registered_action_an_allowed_outcome_and_token_details():
    registered = [e for e in FIXTURE_EVENTS if e["action"] != "local.export"]  # local.export is F6d's action, registered by the build that owns F6d
    assert len(FIXTURE_EVENTS) == 8 and len(registered) == 7
    for event in registered:
        assert check_event(without_seq(event)) == [], event
    assert check_event({"action": "local.export", "outcome": "allowed", "detail": {}}) == ["action_not_registered"]
    assert set(AUDIT_ACTIONS) == {e["action"] for e in registered} | {"cohort.cancel"} and OUTCOMES == ("allowed", "denied", "error")


def test_g02_events_hold_no_case_reference_no_member_id_and_no_free_text():
    details = json.dumps([e["detail"] for e in FIXTURE_EVENTS], sort_keys=True, separators=(",", ":"))
    assert not re.search(r"case_|SYN-|run_synth|\ba[123]\b|\s", details)
    for event in FIXTURE_EVENTS:
        assert all(re.fullmatch(r"[A-Za-z0-9_.:-]{1,64}", v) for v in event["detail"].values())
    assert set().union(*(e["detail"] for e in FIXTURE_EVENTS)) <= set(DETAIL_KEYS) and len(DETAIL_KEYS) == 12


@pytest.mark.parametrize("args,reason", [
    (("cohort.explode", "allowed"), "unregistered action"),
    (("cohort.create", "maybe"), "outcome"),
])
def test_g01n_an_unregistered_action_or_outcome_is_refused(args, reason):
    with pytest.raises(AuditRejected, match=reason):
        make_event(*args)


@pytest.mark.parametrize("detail", [
    {"note": "x"},                              # key not registered
    {"code": "two words"},                      # free text
    {"code": "x" * 65},                         # longer than 64
    {"code": "case_0123456789ab"},              # a case reference
    {"code": "run_abcd1234"},                   # a run id
    {"stage": "line\nbreak"},
    {"code": ""},
])
def test_g02n_detail_values_that_are_not_plain_tokens_are_refused(detail):
    with pytest.raises(AuditRejected):
        make_event("cohort.create", "denied", **detail)
    assert make_event("cohort.create", "denied", code="x" * 64).detail["code"] == "x" * 64


def test_check_event_reports_every_problem_in_a_stored_event():
    bad = {"action": "nope", "outcome": "later", "detail": {"code": "has space", "n": 5, "rows": "case_0123456789ab"}}
    assert check_event(bad) == ["action_not_registered", "outcome_not_allowed", "detail_not_token:code", "detail_not_token:n", "detail_identifier_shape:rows"]


def test_the_events_this_package_writes_equal_the_sx2_fixture_events():
    fixture = {(e["action"], e["outcome"], json.dumps(e["detail"], sort_keys=True)): e for e in FIXTURE_EVENTS}
    produced = []
    refused = admit(synthetic_manifest(3, stages=("variant_frequency", "screen_ligand"), ceiling=10).to_dict(), CTX, SYNTHETIC_CATALOGUE)
    allowed = admit(synthetic_manifest(50, ceiling=3000).to_dict(), CTX, SYNTHETIC_CATALOGUE)
    produced += [refused.audit_events[0], allowed.audit_events[0]]
    queue = CohortQueue(synthetic_manifest(50, ceiling=3000), SYNTHETIC_CATALOGUE, CohortLedger(20000), root_seed=SYNTHETIC_ROOT_SEED)
    drive(queue, PlantedExecutor(SYNTHETIC_CATALOGUE, WORKED_EXAMPLE_PLANTED), workers=1, kill_at=(20, "expression_evidence"))
    produced += queue.audit_events
    run, sealed, register = sealed_run(input_class="case_derived")
    tampered = copy.deepcopy(sealed)
    stage_of(tampered, "toy_float_sum")["credits"] = 99
    produced.append(verify_record(tampered, register=register, account="acct-syn-1", now_s=1).audit_event)
    produced.append(ReplayGate(build_registry(transport=RefusingTransport()), run.blobs).replay(
        sealed, ReplayRequest(sealed["seal"]["record_hash"], "synthetic"), account="acct-syn-1", day="2026-12-25").audit_event)
    register.publish_advisory(sealed["seal"]["record_hash"], "open", "ADV-0001", "2026-12-20")
    produced.append(register.publish_advisory(sealed["seal"]["record_hash"], "open", "ADV-0001", "2026-12-20"))
    shapes = [(e.action, e.outcome, json.dumps(dict(e.detail), sort_keys=True)) for e in produced]
    matched = [shape for shape in shapes if shape in fixture]
    assert {m[0] for m in matched} == {"cohort.create", "cohort.resume", "record.verify", "replay.start", "advisory.publish"} and len(matched) >= 5
    assert [e.to_dict() for e in queue.audit_events] == [{"action": "cohort.resume", "detail": {"why": "lease_expired"}, "outcome": "allowed"}]


def test_cancel_and_the_requeue_after_a_top_up_write_their_own_events():
    queue = CohortQueue(synthetic_manifest(5), SYNTHETIC_CATALOGUE, CohortLedger(100), root_seed=1)
    drive(queue, PlantedExecutor(SYNTHETIC_CATALOGUE), workers=2)
    assert queue.status() == "PARTIAL" and queue.audit_events == []
    queue.ledger.top_up(1000)
    count = queue.resume(5)
    expected = {"action": "cohort.resume", "detail": {"n": str(count), "why": "requeue_denied"}, "outcome": "allowed"}
    assert [e.to_dict() for e in queue.audit_events] == [expected]
    queue.cancel(6)
    assert queue.audit_events[-1].to_dict() == {"action": "cohort.cancel", "detail": {}, "outcome": "allowed"}
    with pytest.raises(QueueError):
        queue.resume()


def test_g03_every_message_this_package_can_say_passes_the_minimal_scope_lint():
    assert F5_OWNED == ("REPLAY_IMPOSSIBLE",) and set(SX2_OWNED) | set(F5_OWNED) == set(TEMPLATES)
    spoken = [TEMPLATES[code] for code in SX2_OWNED] + [FOOTER]
    spoken += [
        render("COHORT_COST_EXCEEDS_CREDITS", credits_needed=fmt_int(ceil2(23600)), credits_available="20,000"),
        render("REPLAY_QUOTA", limit=5, reset="00:00 UTC"),
        render("USAGE_EMPTY", period="2026-10"),
        render("COHORT_CASE_NOT_ALLOWED", k=2),
    ]
    assert len(spoken) == 15 and all(lint_message(t) == [] for t in spoken)
    assert lint_message(TEMPLATES["REPLAY_IMPOSSIBLE"]) == ["too_long"]  # F5's own sentence is longer than SX2's limit; F2b owns it, not this package
    assert load_json("messages.synthetic.json")["footer"] == FOOTER
    for banned in ("diagnosis", "pathogenic", "treatment", "dose", "cure", "recommend", "guarantee"):
        assert lint_message(f"A sentence about {banned} here") == ["banned_word"], banned


def test_g04_every_cohort_refusal_says_nothing_was_started_and_nothing_was_charged():
    assert len(COHORT_REFUSALS) == 6
    for code in COHORT_REFUSALS:
        assert "Nothing was started and nothing was charged" in TEMPLATES[code], code
    refusals = [admit(synthetic_manifest(3, stages=("variant_frequency", "screen_ligand"), ceiling=10).to_dict(), CTX, SYNTHETIC_CATALOGUE).preview.message]
    assert all("Nothing was started and nothing was charged." in m for m in refusals)


def test_a_gate_decision_denial_code_never_leaks_into_the_refusal_text():
    deny = GateDecision.deny("GOV_EGRESS_CEILING")
    ctx = AdmissionContext("lab", LABELS, 20000, sg4_passed=True, case_gate=lambda ref: deny)
    result = admit(synthetic_manifest(4).to_dict(), ctx, SYNTHETIC_CATALOGUE).preview
    assert "GOV_EGRESS_CEILING" not in result.message and result.message.startswith("4 cases need data handling this deployment does not allow.")
