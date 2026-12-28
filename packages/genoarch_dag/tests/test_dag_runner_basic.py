"""Runner: ordinary runs, data flow, hashing, seeds, pins and planning errors."""
import json

import pytest
from dag_helpers import add, chain, make_runner, pin, req
from genoarch_dag import (
    Abstention,
    AbstentionReason,
    CycleError,
    KeyedHasher,
    MemoryBlobStore,
    RunStatus,
    SkipCode,
    StageRegistry,
    StageResult,
    StageStatus,
    derive_seed,
)
from genoarch_dag.runner import check_result


def run_chain(**kw):
    calls = []
    runner = make_runner(chain(("a", "b", "c"), calls), **kw)
    return runner, runner.run(req(["c"]), case_inputs={"case_in": 1}), calls


def test_a_linear_run_completes_and_values_flow_along_the_edges():
    runner, rec, calls = run_chain()
    assert rec.status is RunStatus.COMPLETE and calls == ["a", "b", "c"]
    assert runner.blobs.get(rec.stage("c").output_hash) == {"c_out": 4}
    assert [(i["artifact"], i["from"]) for i in rec.stage("c").inputs] == [("b_out", "b")]
    assert rec.stage("a").inputs[0]["from"] == "case"


def test_a_stage_walks_pending_ready_running_succeeded():
    _, rec, _ = run_chain()
    assert [h["status"] for h in rec.stage("b").history] == ["READY", "RUNNING", "SUCCEEDED"]
    assert rec.stage("b").started_at and rec.stage("b").finished_at


def test_the_record_is_plain_json_with_the_sf6_fields():
    _, rec, _ = run_chain()
    data = json.loads(json.dumps(rec.to_dict()))
    assert {"run_id", "status", "request", "stage_runs", "resource_pins", "environment"} <= set(data)
    assert {"stage", "version", "status", "attempt_group", "determinism_class", "placement", "seed", "container", "input_hash", "output_hash",
            "credits"} <= set(data["stage_runs"][0])
    assert data["engine"]["name"] == "genoarch_dag"


def test_identical_runs_give_byte_identical_records():
    first, second = (json.dumps(run_chain()[1].to_dict(), sort_keys=True) for _ in range(2))
    assert first == second


def test_run_id_follows_the_request_and_the_pins():
    reg = chain(("a",))
    ids = {make_runner(reg).run(req(["a"], seed=s), case_inputs={"case_in": 1}).run_id for s in (1, 2)}
    with_pin = make_runner(reg).run(req(["a"], seed=1), case_inputs={"case_in": 1}, pins=[pin("r")]).run_id
    assert len(ids | {with_pin}) == 3 and all(i.startswith("run_") and len(i) == 16 for i in ids)


def test_seeds_are_derived_for_seeded_stages_and_absent_otherwise():
    reg = StageRegistry()
    add(reg, "seeded", uses_seed=True)
    add(reg, "plain")
    rec = make_runner(reg).run(req(["seeded", "plain"], seed=11))
    assert rec.stage("seeded").seed == derive_seed(11, rec.run_id, "seeded", "g1") and rec.stage("plain").seed is None
    assert rec.stage("seeded").attempt_group == "g1" and rec.stage("seeded").idempotency_key


def test_stage_inputs_are_private_copies():
    reg, seen = StageRegistry(), []
    add(reg, "a", lambda ctx: StageResult.ok({"a_out": {"k": [1]}}))

    def mutate(ctx):
        ctx.inputs["a_out"]["k"].append(99)
        return StageResult.ok({"b_out": 1})

    def observe(ctx):
        seen.append(ctx.inputs["a_out"])
        return StageResult.ok({"c_out": 1})

    add(reg, "b", mutate, requires=["a_out"])
    add(reg, "c", observe, requires=["a_out", "b_out"])
    rec = make_runner(reg).run(req(["c"]))
    assert seen == [{"k": [1]}] and rec.status is RunStatus.COMPLETE


def test_outputs_are_normalised_so_that_consumers_and_replay_see_the_same_thing():
    reg, seen = StageRegistry(), []
    add(reg, "a", lambda ctx: StageResult.ok({"a_out": (1, (2, 3))}))
    add(reg, "b", lambda ctx: seen.append(ctx.inputs["a_out"]) or StageResult.ok({"b_out": 1}), requires=["a_out"])
    make_runner(reg).run(req(["b"]))
    assert seen == [[1, [2, 3]]]


def test_a_stage_may_return_a_plain_mapping():
    reg = StageRegistry()
    add(reg, "a", lambda ctx: {"a_out": 5})
    runner = make_runner(reg)
    rec = runner.run(req(["a"]))
    assert rec.stage("a").status is StageStatus.SUCCEEDED and runner.blobs.get(rec.stage("a").output_hash) == {"a_out": 5}


@pytest.mark.parametrize("value,code", [(7, "bad_output_type"), ({"wrong": 1}, "bad_output_keys"), ({"a_out": 1, "extra": 2}, "bad_output_keys"),
                                        ({"a_out": {1, 2}}, "bad_output_value"), ({"a_out": float("nan")}, "bad_output_value")])
def test_unusable_return_values_fail_the_stage_and_block_its_dependants(value, code):
    reg = StageRegistry()
    add(reg, "a", lambda ctx: value)
    add(reg, "b", requires=["a_out"])
    rec = make_runner(reg).run(req(["b"]))
    assert rec.stage("a").status is StageStatus.FAILED and rec.stage("a").failure.code == code and rec.stage("a").failure.attempts == 1
    assert rec.stage("b").status is StageStatus.BLOCKED and rec.stage("b").blocked_by[0]["class"] == "stage_error" and rec.status is RunStatus.FAILED


def test_unhandled_exceptions_record_the_class_never_the_message():
    reg, events = StageRegistry(), []

    def boom(ctx):
        raise ValueError("secret-value-123")

    add(reg, "a", boom)
    rec = make_runner(reg, sink=lambda kind, **f: events.append({"kind": kind, **f})).run(req(["a"]))
    assert rec.stage("a").failure.code == "unhandled_ValueError"
    assert "secret-value-123" not in json.dumps(rec.to_dict()) + json.dumps(events, default=str)


def test_profile_params_reach_only_their_own_stage():
    reg, seen = StageRegistry(), {}

    def make(name):
        def fn(ctx):
            seen[name] = dict(ctx.params)
            return StageResult.ok({f"{name}_out": 1})
        return fn

    for name in ("a", "b"):
        add(reg, name, make(name))
    make_runner(reg).run(req(["a", "b"], params={"a": {"n": 3}}))
    assert seen == {"a": {"n": 3}, "b": {}}


def test_case_inputs_are_hashed_into_the_record_and_never_stored():
    reg = StageRegistry()
    add(reg, "a", lambda ctx: StageResult.ok({"a_out": 1}), requires=["case_in"])
    runner = make_runner(reg)
    rec = runner.run(req(["a"]), case_inputs={"case_in": {"private": 12345}})
    digest = rec.request["case_input_hashes"]["case_in"]
    assert len(digest) == 64 and not runner.blobs.has(digest) and "12345" not in json.dumps(rec.to_dict())


def test_a_null_case_input_skips_the_stages_that_need_it():
    calls = []
    rec = make_runner(chain(("a", "b"), calls)).run(req(["b"]), case_inputs={"case_in": None})
    assert calls == [] and rec.stage("a").skip.code is SkipCode.INPUT_UNAVAILABLE and rec.stage("b").skip.code is SkipCode.UPSTREAM_SKIPPED
    assert rec.status is RunStatus.FAILED


def test_a_producer_that_yields_none_means_the_branch_was_not_taken():
    reg = StageRegistry()
    add(reg, "a", lambda ctx: StageResult.ok({"a_out": None}))
    add(reg, "b", requires=["a_out"])
    add(reg, "c", requires=["b_out"])
    rec = make_runner(reg).run(req(["c"]))
    assert (rec.stage("b").skip.code, rec.stage("c").skip.code) == (SkipCode.BRANCH_NOT_TAKEN, SkipCode.UPSTREAM_SKIPPED)
    assert rec.stage("c").skip.origin_stage == "b" and rec.status is RunStatus.COMPLETE


def test_unavailable_inputs_are_recorded_as_skipped_stages():
    reg = StageRegistry()
    add(reg, "a", requires=["ext"])
    add(reg, "b")
    rec = make_runner(reg).run(req(["a", "b"]))
    assert rec.stage("a").status is StageStatus.SKIPPED and rec.stage("a").skip.code is SkipCode.INPUT_UNAVAILABLE
    assert rec.status is RunStatus.PARTIAL and rec.plan["skipped"][0]["stage"] == "a"


def test_planning_errors_surface_before_anything_runs_or_is_logged():
    reg, events = StageRegistry(), []
    add(reg, "a", requires=["b_out"])
    add(reg, "b", requires=["a_out"])
    with pytest.raises(CycleError):
        make_runner(reg, sink=lambda kind, **f: events.append(kind)).run(req(["a"]))
    assert events == []


def test_duplicate_pins_and_bad_runner_arguments_are_refused():
    reg = chain(("a",))
    with pytest.raises(ValueError):
        make_runner(reg).run(req(["a"]), case_inputs={"case_in": 1}, pins=[pin("r"), pin("r")])
    with pytest.raises(ValueError):
        make_runner(reg, max_preemptions=-1)
    with pytest.raises(ValueError):
        make_runner(reg, hasher=KeyedHasher(b"k" * 16), blobs=MemoryBlobStore())


def test_dated_runs_deny_stages_whose_pin_is_missing_or_refused():
    reg = StageRegistry()
    add(reg, "has_pin", resources=["r_ok"])
    add(reg, "no_pin", resources=["r_missing"])
    add(reg, "refused", resources=["r_refused"])
    add(reg, "approx", resources=["r_approx"])
    pins = [pin("r_ok"), pin("r_refused", mode="refused", retained=False), pin("r_approx", mode="approximate")]
    rec = make_runner(reg).run(req(["has_pin", "no_pin", "refused", "approx"], asof="2026-11-30"), pins=pins)
    assert {s.stage: s.status.value for s in rec.stage_runs} == {"has_pin": "SUCCEEDED", "no_pin": "DENIED", "refused": "DENIED", "approx": "SUCCEEDED"}
    assert rec.stage("no_pin").denial.code == "ASOF_NO_SNAPSHOT" and "r_missing" in rec.stage("no_pin").denial.detail
    assert rec.stage("refused").credits_reserved == 0 and rec.asof_mode_counts() == {"exact": 1, "refused": 1, "approximate": 1}


def test_undated_runs_do_not_need_pins():
    reg = StageRegistry()
    add(reg, "a", resources=["anything"])
    assert make_runner(reg).run(req(["a"])).status is RunStatus.COMPLETE


def test_a_keyed_hasher_changes_every_digest_and_the_scheme_is_recorded():
    reg = chain(("a",))
    plain = make_runner(reg).run(req(["a"]), case_inputs={"case_in": 1})
    key = KeyedHasher(b"synthetic-key-0123456789")
    keyed_runner = make_runner(reg, hasher=key)
    keyed = keyed_runner.run(req(["a"]), case_inputs={"case_in": 1})
    assert (plain.hash_scheme, keyed.hash_scheme) == ("sha256", "hmac-sha256")
    assert plain.stage("a").input_hash != keyed.stage("a").input_hash and plain.stage("a").output_hash != keyed.stage("a").output_hash
    assert "synthetic-key-0123456789" not in json.dumps(keyed.to_dict())


# ---- check_result: what a stage function may return -------------------------------------------------------------------------------------------
def result_spec():
    reg = StageRegistry()
    add(reg, "s", lambda ctx: {"s_out": 1})
    return reg.get("s")


def test_check_result_accepts_a_plain_mapping_and_normalises_its_values():
    outcome = check_result(result_spec(), {"s_out": {"b": 2.0, "a": [1, 2.5]}})
    assert isinstance(outcome, StageResult) and outcome.outputs == {"s_out": {"a": [1, 2.5], "b": 2}} and outcome.credits_used is None
    assert isinstance(outcome.outputs["s_out"]["b"], int)  # an integral float arrives as an int, the canonical rule


def test_check_result_keeps_the_measured_credits_of_a_stage_result():
    outcome = check_result(result_spec(), StageResult.ok({"s_out": 1}, credits_used=3))
    assert isinstance(outcome, StageResult) and outcome.credits_used == 3


def test_check_result_passes_an_abstention_through_untouched():
    abstention = StageResult(abstention=Abstention(AbstentionReason.NO_EVIDENCE_FOUND, "nothing found", "add evidence"))
    assert check_result(result_spec(), abstention) is abstention


@pytest.mark.parametrize("raw,code", [
    (None, "bad_output_type"), (5, "bad_output_type"), ("text", "bad_output_type"), ([("s_out", 1)], "bad_output_type"),
    ({}, "bad_output_keys"), ({"other": 1}, "bad_output_keys"), ({"s_out": 1, "extra": 2}, "bad_output_keys"),
    ({"s_out": {1, 2}}, "bad_output_value"), ({"s_out": float("nan")}, "bad_output_value"), ({"s_out": object()}, "bad_output_value"),
    ({"s_out": {1: "non-string key"}}, "bad_output_value"),
])
def test_check_result_names_the_reason_an_unusable_return_value_is_refused(raw, code):
    assert check_result(result_spec(), raw) == code
