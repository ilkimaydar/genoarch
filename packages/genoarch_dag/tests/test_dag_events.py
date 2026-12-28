"""Provenance events: what the runner emits to its sink, in what order, and what it must never put in them."""
import inspect
import json

import pytest
from dag_helpers import add, chain, make_runner, pin, req, scripted
from genoarch_dag import (
    EMITTED_EVENT_KINDS,
    CancelToken,
    EventSink,
    GateDecision,
    InfrastructureError,
    PreemptedError,
    StageCancelled,
    StageRegistry,
    StageResult,
)
from genoarch_dag.runner import _Run


def collect(reg, request, *, inputs=None, pins=(), cancel=None, **kw):
    """Run and return (record, events); each event is a dict with ``kind`` and every keyword the sink received."""
    events = []
    runner = make_runner(reg, sink=lambda kind, **f: events.append({"kind": kind, **f}), **kw)
    rec = runner.run(request, case_inputs=inputs, pins=pins, cancel=cancel)
    return rec, events


def kinds(events, stage=None):
    return [e["kind"] for e in events if stage is None or e.get("stage") == stage]


def test_a_simple_run_emits_the_expected_sequence_with_the_run_first_and_last():
    rec, events = collect(chain(("a", "b")), req(["b"]), inputs={"case_in": 1})
    assert kinds(events) == ["run_started"] + ["credits_reserved", "stage_started", "credits_settled", "stage_succeeded"] * 2 + ["run_finished"]
    assert {e["run_id"] for e in events} == {rec.run_id} and events[0]["stage"] is None and events[-1]["stage"] is None


def test_every_event_uses_only_the_fields_of_the_sink_signature_and_a_valid_time():
    allowed = set(inspect.signature(EventSink.__call__).parameters) - {"self", "kind"}
    _, events = collect(chain(("a", "b")), req(["b"]), inputs={"case_in": 1})
    for event in events:
        assert set(event) - {"kind"} <= allowed and {"run_id", "at"} <= set(event)
        assert event["at"].endswith("Z") and len(event["at"]) == 24
    assert [e["at"] for e in events] == sorted(e["at"] for e in events)


def test_the_event_stream_is_deterministic():
    runs = [json.dumps(collect(chain(("a", "b")), req(["b"]), inputs={"case_in": 1})[1], sort_keys=True) for _ in range(2)]
    assert runs[0] == runs[1]


def test_started_events_carry_inputs_params_and_the_attempt_identity():
    reg = StageRegistry()
    add(reg, "a", requires=["case_in"], uses_seed=True, resources=["res_a"])
    rec, events = collect(reg, req(["a"], params={"a": {"k": 2}}), inputs={"case_in": 1}, pins=[pin("res_a")])
    started = next(e for e in events if e["kind"] == "stage_started")
    a = rec.stage("a")
    assert started["used"] == [{"artifact": "case_in", "hash": a.inputs[0]["hash"]}] and len(started["params_hash"]) == 64
    assert started["detail"] == {"attempt": 1, "try_no": 1, "attempt_group": "g1", "seed": a.seed, "lease_s": 120, "idempotency_key": a.idempotency_key}
    called = next(e for e in events if e["kind"] == "resource_called")
    assert called["activity"] == "res_a" and called["detail"] == {"pin_kind": "release_tag", "asof_mode": "exact", "pin": "synthetic-res_a"}
    assert started["agent"] == {"software": "genoarch_dag", "stage": "a", "version": "1.0.0", "container": None} and started["activity"] == "a"


def test_success_events_list_the_generated_artifacts_in_name_order_with_a_duration():
    reg = StageRegistry()
    add(reg, "a", lambda ctx: StageResult.ok({"z_art": 1, "a_art": 2}), produces=["z_art", "a_art"])
    rec, events = collect(reg, req(["a"]))
    done = next(e for e in events if e["kind"] == "stage_succeeded")
    assert [g["artifact"] for g in done["generated"]] == ["a_art", "z_art"] and done["output_hash"] == rec.stage("a").output_hash
    assert isinstance(done["duration_ms"], int) and done["duration_ms"] >= 0


def test_credit_events_report_holds_use_and_refunds():
    reg = StageRegistry()
    add(reg, "a", scripted([InfrastructureError(code="x")], ("a_out",)), estimated_credits=4)
    _, events = collect(reg, req(["a"]))
    assert kinds(events, "a") == ["credits_reserved", "stage_started", "credits_refunded", "stage_attempt_failed", "credits_reserved", "stage_started",
                                  "credits_settled", "stage_succeeded"]
    refunded = next(e for e in events if e["kind"] == "credits_refunded")
    failed = next(e for e in events if e["kind"] == "stage_attempt_failed")
    settled = next(e for e in events if e["kind"] == "credits_settled")
    assert refunded["detail"] == {"hold": "h1", "amount": 4, "reason": "infrastructure"} and settled["detail"] == {"hold": "h2", "used": 4, "released": 0}
    assert failed["detail"]["retry"] is True and failed["detail"]["code"] == "x" and failed["detail"]["backoff_s"] > 0


def test_a_preempted_try_emits_stage_preempted_and_no_attempt_failed():
    reg = StageRegistry()
    add(reg, "a", scripted([PreemptedError()], ("a_out",)))
    _, events = collect(reg, req(["a"]))
    assert "stage_preempted" in kinds(events) and "stage_attempt_failed" not in kinds(events)
    assert next(e for e in events if e["kind"] == "stage_preempted")["detail"] == {"try_no": 1, "preemptions": 1}


def test_cache_hits_are_logged_before_the_success_that_they_cause():
    reg = chain(("a",))
    runner_events = []
    runner = make_runner(reg, sink=lambda kind, **f: runner_events.append((kind, f)))
    runner.run(req(["a"]), case_inputs={"case_in": 1})
    runner_events.clear()
    runner.run(req(["a"]), case_inputs={"case_in": 1})
    assert [k for k, _ in runner_events] == ["run_started", "cache_hit", "stage_succeeded", "run_finished"]
    assert runner_events[2][1]["detail"] == {"cache_hit": True}


def test_denied_blocked_skipped_and_abstained_stages_emit_a_single_terminal_event_each():
    reg = StageRegistry()
    add(reg, "abst", lambda ctx: StageResult.abstain("below_threshold"))
    add(reg, "after_abst", requires=["abst_out"])
    add(reg, "denied", estimated_credits=999)
    add(reg, "after_denied", requires=["denied_out"])
    add(reg, "gone", requires=["ext"])
    _, events = collect(reg, req(["after_abst", "after_denied", "gone"], ceiling=10))
    terminal = {e["stage"]: e["kind"] for e in events if e["kind"] in {"stage_abstained", "stage_denied", "stage_blocked", "stage_skipped"}}
    assert terminal == {"abst": "stage_abstained", "after_abst": "stage_abstained", "denied": "stage_denied", "after_denied": "stage_blocked",
                        "gone": "stage_skipped"}
    propagated = next(e for e in events if e["kind"] == "stage_abstained" and e["stage"] == "after_abst")
    assert propagated["detail"] == {"reason": "upstream_abstained", "propagated": True, "origin_stage": "abst", "origin_reason": "below_threshold",
                                    "via": ["abst"]}
    blocked = next(e for e in events if e["kind"] == "stage_blocked")
    assert blocked["detail"]["blocked_by"] == [{"stage": "denied", "status": "DENIED", "class": "insufficient_credits"}]


def test_run_finished_repeats_the_totals_of_the_record():
    rec, events = collect(chain(("a", "b")), req(["b"]), inputs={"case_in": 1})
    assert events[-1]["detail"] == {"status": "COMPLETE", "counts": {"SUCCEEDED": 2}, "spent": rec.ledger["spent"], "refunded": rec.ledger["refunded"]}


def test_cancel_events_name_the_reason_once():
    token = CancelToken()

    def a_fn(ctx):
        token.cancel("user")
        raise StageCancelled(credits_used=0)

    reg = StageRegistry()
    add(reg, "a2", a_fn, requires=["case_in"], estimated_credits=1)
    _, events = collect(reg, req(["a2"]), inputs={"case_in": 1}, cancel=token)
    assert kinds(events).count("run_cancel_requested") == 1 and next(e for e in events if e["kind"] == "run_cancel_requested")["detail"] == {"reason": "user"}
    assert "stage_cancelling" in kinds(events) and "stage_cancelled" in kinds(events)


def test_events_never_contain_case_references_governance_ids_or_exception_text():
    reg = StageRegistry()

    def boom(ctx):
        raise ValueError("private-exception-text")

    add(reg, "a", boom, requires=["case_in"])
    rec, events = collect(reg, req(["a"]), inputs={"case_in": {"secret": 424242}}, gate=lambda r: GateDecision.allow())
    text = json.dumps(events, default=str)
    assert all(s not in text for s in ("SYN-T", "SYN-GOV-T", "private-exception-text", "424242", "secret"))
    assert rec.stage("a").failure.code == "unhandled_ValueError"


def test_a_sink_that_raises_stops_the_run_so_nothing_happens_unlogged():
    calls = []
    reg = StageRegistry()
    add(reg, "a", lambda ctx: calls.append("a") or StageResult.ok({"a_out": 1}))
    add(reg, "b", lambda ctx: calls.append("b") or StageResult.ok({"b_out": 1}), requires=["a_out"])
    seen = []

    def sink(kind, **fields):
        seen.append(kind)
        if kind == "stage_succeeded":
            raise RuntimeError("log is full")

    with pytest.raises(RuntimeError, match="log is full"):
        make_runner(reg, sink=sink).run(req(["b"]))
    assert calls == ["a"] and seen[-1] == "stage_succeeded"


def test_every_emitted_kind_is_declared_and_every_declared_kind_is_reachable():
    seen = set()

    def sink(kind, **fields):
        seen.add(kind)

    def always_fails(ctx):
        raise ValueError("x")

    mixed = StageRegistry()
    add(mixed, "f", scripted([InfrastructureError(code="x"), PreemptedError()], ("f_out",)), requires=["case_in"], resources=["res"])
    add(mixed, "bad", always_fails)
    add(mixed, "after_bad", requires=["bad_out"])
    add(mixed, "dear", estimated_credits=99)
    add(mixed, "abst", lambda ctx: StageResult.abstain("below_threshold"))
    add(mixed, "after_abst", requires=["abst_out"])
    add(mixed, "gone", requires=["ext"])
    mixed_request = req(["f", "after_bad", "dear", "after_abst", "gone"], ceiling=50, asof="2026-11-30")
    make_runner(mixed, sink=sink).run(mixed_request, case_inputs={"case_in": 1}, pins=[pin("res")])

    cached = make_runner(chain(("a",)), sink=sink)
    cached.run(req(["a"]), case_inputs={"case_in": 1})
    cached.run(req(["a"]), case_inputs={"case_in": 1})

    token = CancelToken()

    def stops_mid(ctx):
        token.cancel("mid")
        raise StageCancelled(credits_used=0)

    stopping = StageRegistry()
    add(stopping, "c1", stops_mid)
    make_runner(stopping, sink=sink).run(req(["c1"]), cancel=token)
    late, late_token = StageRegistry(), CancelToken()
    add(late, "c2", lambda ctx: (late_token.cancel("late"), StageResult.ok({"c2_out": 1}))[1])
    make_runner(late, sink=sink).run(req(["c2"]), cancel=late_token)
    assert seen == set(EMITTED_EVENT_KINDS) and len(set(EMITTED_EVENT_KINDS)) == len(EMITTED_EVENT_KINDS)


def test_emitting_an_undeclared_kind_is_a_programming_error():
    runner = make_runner(chain(("a",)))
    state = _Run(runner, req(["a"]), {"case_in": 1}, (), CancelToken())
    with pytest.raises(ValueError, match="unknown provenance event kind"):
        state._emit("stage_teleported")
