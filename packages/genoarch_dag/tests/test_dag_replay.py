"""Replay: exact stages must hash identically, tolerance stages may differ inside their bound, stored-output stages are re-read, drift is reported."""
import copy
import json
import random

import pytest
from dag_helpers import add, make_runner, pin, req, scripted
from genoarch_dag import (
    DeterminismClass,
    InfrastructureError,
    KeyedHasher,
    MemoryBlobStore,
    ReplayError,
    ReplayReport,
    StageRegistry,
    StageReplay,
    StageResult,
    Verdict,
    replay,
)
from genoarch_dag.replay import compare_numbers

VALUES = [0.1, 0.2, 0.3]  # SYNTHETIC: their float sum depends on the order of addition (0.6000000000000001 forward, 0.6 backward)


def total(values, backward):
    acc = 0.0
    for x in (reversed(values) if backward else values):
        acc += x
    return acc


def registry(backward=False, calls=None, tolerance=None, version="1.0.0"):
    """Six stages that cover every determinism class; ``backward`` flips the summation order, as another library version might."""
    reg = StageRegistry()

    def draws(ctx):
        rng = random.Random(ctx.seed)
        return StageResult.ok({"draws": [rng.random() for _ in range(3)]})

    def total_tol(ctx):
        return StageResult.ok({"total_tol": total(ctx.inputs["values"], backward), "n": len(ctx.inputs["values"])})

    def total_exact(ctx):
        return StageResult.ok({"total_exact": total(ctx.inputs["values"], backward)})

    def stored(ctx):
        if calls is not None:
            calls.append("stored")
        return StageResult.ok({"stored_out": {"note": "SYNTHETIC stored output"}})

    add(reg, "draws", draws, uses_seed=True, produces=["draws"], version=version)
    add(reg, "total_tol", total_tol, requires=["values"], produces=["total_tol", "n"], determinism_class="tolerance", tolerance=tolerance or {"rel": 1e-9})
    add(reg, "total_exact", total_exact, requires=["values"], produces=["total_exact"])
    add(reg, "stored", stored, determinism_class="replay_stored_output", replay_source="synthetic_stored_output", produces=["stored_out"])
    add(reg, "abst", lambda ctx: StageResult.abstain("no_evidence_found", detail="synthetic"), produces=["abst_out"])
    add(reg, "after_abst", requires=["abst_out"], produces=["after_out"])
    return reg


ALL = ["draws", "total_tol", "total_exact", "stored", "after_abst"]


def record(blobs=None, asof=None, pins=(), **kw):
    runner = make_runner(registry(), blobs=blobs, **kw)
    rec = runner.run(req(ALL, asof=asof), case_inputs={"values": VALUES}, pins=pins)
    return json.loads(json.dumps(rec.to_dict())), runner.blobs


def verdicts(report):
    return {s.stage: s.verdict.value for s in report.stages}


def do_replay(rec, blobs, reg=None, asof=None, values=VALUES, **kw):
    return replay(rec, asof, registry=reg if reg is not None else registry(), blobs=blobs, case_inputs={"values": values}, **kw)


def detail(report, stage):
    return next(s for s in report.stages if s.stage == stage).detail


def test_replaying_a_run_unchanged_gives_identical_hashes_and_the_expected_verdicts():
    rec, blobs = record()
    report = do_replay(rec, blobs)
    assert verdicts(report) == {"draws": "identical", "total_tol": "identical", "total_exact": "identical", "stored": "stored_output_reread",
                                "abst": "identical", "after_abst": "not_replayed"}
    assert report.ok and report.counts() == {"identical": 4, "not_replayed": 1, "stored_output_reread": 1} and report.run_id == rec["run_id"]


def test_a_stored_output_stage_is_not_executed_during_replay():
    calls = []
    rec, blobs = record()
    do_replay(rec, blobs, registry(calls=calls))
    assert calls == []


def test_a_float_order_change_inside_the_tolerance_is_caught_as_within_tolerance_and_an_exact_stage_is_a_mismatch():
    rec, blobs = record()
    report = do_replay(rec, blobs, registry(backward=True))
    tol = next(s for s in report.stages if s.stage == "total_tol")
    assert tol.verdict is Verdict.WITHIN_TOLERANCE and 0 < tol.max_rel_diff < 1e-9 and tol.max_abs_diff > 0 and tol.new_output_hash != tol.old_output_hash
    assert report.verdict_of("total_exact") is Verdict.MISMATCH and "declared exact" in detail(report, "total_exact")
    assert report.ok is False and report.counts()["mismatch"] == 1


def test_a_change_outside_the_declared_bound_is_a_mismatch_with_its_size():
    rec, blobs = record()
    report = do_replay(rec, blobs, registry(backward=True, tolerance={"rel": 1e-30}))
    tol = next(s for s in report.stages if s.stage == "total_tol")
    assert tol.verdict is Verdict.MISMATCH and "outside the declared bound" in tol.detail and tol.max_rel_diff > 1e-30


def test_integers_and_structure_must_match_exactly_even_in_a_tolerance_stage():
    rec, blobs = record()
    reg = registry(backward=True)
    spec = reg.get("total_tol")
    changed = StageRegistry()
    for name in reg.names():
        original = reg.get(name)
        if name == "total_tol":
            def fn(ctx, spec=spec):
                out = dict(spec.fn(ctx).outputs)
                out["n"] += 1
                return StageResult.ok(out)
            from dataclasses import replace
            original = replace(spec, fn=fn)
        changed.register(original)
    report = do_replay(rec, blobs, changed)
    assert report.verdict_of("total_tol") is Verdict.MISMATCH and "integers differ" in detail(report, "total_tol")


def test_the_seed_makes_a_seeded_stage_reproduce_and_a_changed_seed_is_caught():
    rec, blobs = record()
    assert do_replay(rec, blobs).verdict_of("draws") is Verdict.IDENTICAL
    tampered = copy.deepcopy(rec)
    next(s for s in tampered["stage_runs"] if s["stage"] == "draws")["seed"] += 1
    report = do_replay(tampered, blobs)
    assert report.verdict_of("draws") is Verdict.MISMATCH and "seed" in detail(report, "draws")


def test_a_seed_recorded_for_a_stage_without_one_is_a_mismatch():
    rec, blobs = record()
    next(s for s in rec["stage_runs"] if s["stage"] == "total_exact")["seed"] = 5
    assert do_replay(rec, blobs).verdict_of("total_exact") is Verdict.MISMATCH


def test_a_changed_stage_version_makes_the_replay_impossible():
    rec, blobs = record()
    report = do_replay(rec, blobs, registry(version="2.0.0"))
    assert report.verdict_of("draws") is Verdict.REPLAY_IMPOSSIBLE and "stage version is 2.0.0" in detail(report, "draws") and report.ok is False


def test_a_changed_determinism_class_or_container_is_a_mismatch():
    rec, blobs = record()
    other = registry()
    from dataclasses import replace
    swapped = StageRegistry()
    for name in other.names():
        spec = other.get(name)
        if name == "total_exact":
            spec = replace(spec, determinism_class=DeterminismClass.TOLERANCE, tolerance={"rel": 1e-9})
        if name == "draws":
            spec = replace(spec, container="sha256:" + "c" * 64)
        swapped.register(spec)
    report = do_replay(rec, blobs, swapped)
    assert report.verdict_of("total_exact") is Verdict.MISMATCH and report.verdict_of("draws") is Verdict.MISMATCH


def test_a_stage_missing_from_the_registry_cannot_be_replayed():
    rec, blobs = record()
    report = do_replay(rec, blobs, StageRegistry())
    assert report.verdict_of("draws") is Verdict.REPLAY_IMPOSSIBLE and report.verdict_of("after_abst") is Verdict.NOT_REPLAYED


def test_tampered_inputs_parameters_or_input_hashes_are_a_mismatch():
    rec, blobs = record()
    bad_hash = copy.deepcopy(rec)
    next(s for s in bad_hash["stage_runs"] if s["stage"] == "total_exact")["input_hash"] = "0" * 64
    assert do_replay(bad_hash, blobs).verdict_of("total_exact") is Verdict.MISMATCH
    bad_params = copy.deepcopy(rec)
    bad_params["request"]["profile"]["params"] = {"total_exact": {"k": 1}}
    assert do_replay(bad_params, blobs).verdict_of("total_exact") is Verdict.MISMATCH


def test_case_inputs_must_be_supplied_again_and_match_their_digest():
    rec, blobs = record()
    missing = replay(rec, None, registry=registry(), blobs=blobs)
    wrong = do_replay(rec, blobs, values=[0.1, 0.2, 0.4])
    assert missing.verdict_of("total_exact") is Verdict.REPLAY_IMPOSSIBLE and "was not supplied again" in detail(missing, "total_exact")
    assert wrong.verdict_of("total_exact") is Verdict.REPLAY_IMPOSSIBLE and "does not match the recorded digest" in detail(wrong, "total_exact")
    assert missing.verdict_of("draws") is Verdict.IDENTICAL  # a stage that needs no case input still replays


def test_stored_inputs_that_are_gone_or_corrupt_make_the_replay_impossible():
    reg = StageRegistry()
    add(reg, "first", lambda ctx: StageResult.ok({"first_out": 1}))
    add(reg, "second", lambda ctx: StageResult.ok({"second_out": ctx.inputs["first_out"] + 1}), requires=["first_out"])
    runner = make_runner(reg)
    rec = json.loads(json.dumps(runner.run(req(["second"])).to_dict()))
    digest = rec["stage_runs"][1]["inputs"][0]["hash"]
    runner.blobs.corrupt(digest, "999")
    assert replay(rec, None, registry=reg, blobs=runner.blobs).verdict_of("second") is Verdict.REPLAY_IMPOSSIBLE
    assert replay(rec, None, registry=reg, blobs=MemoryBlobStore()).verdict_of("second") is Verdict.REPLAY_IMPOSSIBLE


def test_a_missing_or_corrupt_stored_output_is_reported_for_a_stored_output_stage():
    rec, blobs = record()
    digest = next(s for s in rec["stage_runs"] if s["stage"] == "stored")["output_hash"]
    assert do_replay(rec, MemoryBlobStore()).verdict_of("stored") is Verdict.REPLAY_IMPOSSIBLE
    blobs.corrupt(digest, '{"stored_out": "changed"}')
    assert do_replay(rec, blobs).verdict_of("stored") is Verdict.MISMATCH


def test_a_missing_stored_output_is_reported_for_a_tolerance_stage_whose_hash_differs():
    rec, blobs = record()
    digest = next(s for s in rec["stage_runs"] if s["stage"] == "total_tol")["output_hash"]
    blobs.corrupt(digest, "1")
    assert do_replay(rec, blobs, registry(backward=True)).verdict_of("total_tol") is Verdict.REPLAY_IMPOSSIBLE


def test_a_stage_that_raises_or_returns_rubbish_on_replay_is_a_mismatch_without_its_message():
    rec, blobs = record()
    broken = StageRegistry()
    from dataclasses import replace
    good = registry()
    for name in good.names():
        spec = good.get(name)
        if name == "total_exact":
            spec = replace(spec, fn=lambda ctx: (_ for _ in ()).throw(ValueError("secret-text")))
        if name == "draws":
            spec = replace(spec, fn=lambda ctx: 42)
        broken.register(spec)
    report = do_replay(rec, blobs, broken)
    details = {s.stage: s.detail for s in report.stages}
    assert report.verdict_of("total_exact") is Verdict.MISMATCH and details["total_exact"] == "re-execution raised ValueError"
    assert "secret-text" not in json.dumps(details)
    assert report.verdict_of("draws") is Verdict.MISMATCH and "unusable result" in details["draws"]


def test_a_replay_names_the_record_date_only_and_refuses_another_one():
    resource_registry = registry()
    rec, blobs = record(asof="2026-11-30")
    assert rec["request"]["knowledge_asof"] == "2026-11-30"
    assert do_replay(rec, blobs, resource_registry, asof="2026-11-30").ok
    for wrong in (None, "2026-12-01"):
        with pytest.raises(ReplayError, match="record's own date"):
            do_replay(rec, blobs, resource_registry, asof=wrong)
    undated, blobs2 = record()
    with pytest.raises(ReplayError):
        do_replay(undated, blobs2, asof="2026-11-30")


def test_pins_that_were_not_retained_or_recorded_make_a_dated_replay_impossible():
    reg = StageRegistry()
    add(reg, "uses_a", lambda ctx: StageResult.ok({"uses_a_out": 1}), resources=["res_a"])
    add(reg, "uses_b", lambda ctx: StageResult.ok({"uses_b_out": 1}), resources=["res_b"])
    runner = make_runner(reg)
    pins = [pin("res_a"), pin("res_b", mode="approximate", retained=False)]
    rec = json.loads(json.dumps(runner.run(req(["uses_a", "uses_b"], asof="2026-11-30"), pins=pins).to_dict()))
    report = replay(rec, "2026-11-30", registry=reg, blobs=runner.blobs)
    assert report.verdict_of("uses_a") is Verdict.IDENTICAL and report.verdict_of("uses_b") is Verdict.REPLAY_IMPOSSIBLE
    assert "not retained" in detail(report, "uses_b")
    rec["resource_pins"] = [p for p in rec["resource_pins"] if p["resource"] != "res_b"]
    assert "no pin was recorded" in detail(replay(rec, "2026-11-30", registry=reg, blobs=runner.blobs), "uses_b")


def test_the_replayed_stage_sees_the_recorded_context():
    seen = []
    reg = StageRegistry()
    add(reg, "a", scripted([InfrastructureError(code="x")], ("a_out",), seen), uses_seed=True, resources=["res_a"])
    runner = make_runner(reg)
    rec = json.loads(json.dumps(runner.run(req(["a"], asof="2026-11-30"), pins=[pin("res_a")]).to_dict()))
    seen.clear()
    spy_context = []

    def spy(ctx):
        spy_context.append(ctx)
        return StageResult.ok({"a_out": 1})

    spy_reg = StageRegistry()
    add(spy_reg, "a", spy, uses_seed=True, resources=["res_a"])
    report = replay(rec, "2026-11-30", registry=spy_reg, blobs=runner.blobs)
    ctx = spy_context[0]
    stored = rec["stage_runs"][0]
    assert report.verdict_of("a") is Verdict.IDENTICAL and ctx.seed == stored["seed"] and ctx.idempotency_key == stored["idempotency_key"]
    assert (ctx.knowledge_asof, ctx.attempt, ctx.cancel_requested(), ctx.resources["res_a"].pin) == ("2026-11-30", 1, False, "synthetic-res_a")


def test_replay_never_writes_to_the_blob_store():
    class Counting(MemoryBlobStore):
        puts = 0

        def put(self, value):
            Counting.puts += 1
            return super().put(value)

    rec, blobs = record(blobs=Counting())
    before = Counting.puts
    do_replay(rec, blobs, registry(backward=True))
    assert Counting.puts == before


def test_only_succeeded_and_abstained_stages_are_replayed():
    reg = StageRegistry()
    add(reg, "bad", lambda ctx: (_ for _ in ()).throw(ValueError("x")))
    add(reg, "after_bad", requires=["bad_out"])
    add(reg, "dear", estimated_credits=99)
    add(reg, "gone", requires=["ext"])
    add(reg, "fine")
    runner = make_runner(reg)
    rec = json.loads(json.dumps(runner.run(req(["after_bad", "dear", "gone", "fine"], ceiling=10)).to_dict()))
    report = replay(rec, None, registry=reg, blobs=runner.blobs)
    assert verdicts(report) == {"bad": "not_replayed", "after_bad": "not_replayed", "dear": "not_replayed", "gone": "not_replayed", "fine": "identical"}
    assert report.ok


def test_a_cache_served_stage_replays_like_any_other():
    runner = make_runner(registry())
    runner.run(req(ALL), case_inputs={"values": VALUES})
    rec = json.loads(json.dumps(runner.run(req(ALL), case_inputs={"values": VALUES}).to_dict()))
    assert next(s for s in rec["stage_runs"] if s["stage"] == "draws")["cache_hit"] is True
    assert replay(rec, None, registry=registry(), blobs=runner.blobs, case_inputs={"values": VALUES}).ok


def test_a_keyed_record_needs_the_same_key_to_replay():
    key = KeyedHasher(b"synthetic-key-0123456789")
    runner = make_runner(registry(), hasher=key)
    rec = json.loads(json.dumps(runner.run(req(ALL), case_inputs={"values": VALUES}).to_dict()))
    good = replay(rec, None, registry=registry(), blobs=runner.blobs, case_inputs={"values": VALUES}, hasher=key)
    wrong = replay(rec, None, registry=registry(), blobs=runner.blobs, case_inputs={"values": VALUES}, hasher=KeyedHasher(b"another-key-0123456789"))
    assert good.ok and good.hash_scheme == "hmac-sha256" and not wrong.ok
    with pytest.raises(ReplayError, match="hash"):
        replay(rec, None, registry=registry(), blobs=runner.blobs, case_inputs={"values": VALUES})


def test_the_report_serialises_to_json_and_exposes_its_parts():
    rec, blobs = record()
    report = do_replay(rec, blobs, registry(backward=True))
    data = json.loads(json.dumps(report.to_dict()))
    assert isinstance(report, ReplayReport) and all(isinstance(s, StageReplay) for s in report.stages)
    assert data["ok"] is False and data["counts"] == report.counts() and data["stages"][0].keys() == {
        "stage", "status", "determinism_class", "verdict", "detail", "old_output_hash", "new_output_hash", "max_rel_diff", "max_abs_diff"}
    with pytest.raises(KeyError):
        report.verdict_of("no_such_stage")


# ---- compare_numbers --------------------------------------------------------------------------------------------------------------------------
def test_compare_numbers_accepts_floats_inside_the_bound_and_reports_the_largest_differences():
    ok, rel, diff, why = compare_numbers({"a": [1.0, 2.0], "b": 3.0}, {"a": [1.0, 2.0000000002], "b": 3.0}, 1e-9, 0.0)
    assert ok and why == "" and 0 < rel < 1e-9 and 0 < diff < 1e-9


@pytest.mark.parametrize("old,new,why", [
    (1.0, 1.1, "differs by"), ([1.0], [1.0, 2.0], "different length"), ({"a": 1.0}, {"b": 1.0}, "different keys"), ("x", "y", "differs"), (True, 1, "differs"),
    (None, 0, "differs"), (1, 2, "integers differ"), (1.0, "1.0", "differs"), ([1.0], {"a": 1.0}, "different type"), (True, False, "differs"),
])
def test_compare_numbers_rejects_everything_else(old, new, why):
    ok, _, _, reason = compare_numbers(old, new, 1e-9, 0.0)
    assert not ok and why in reason


def test_compare_numbers_treats_an_int_and_a_float_as_numbers_and_honours_the_absolute_bound():
    assert compare_numbers(1, 1.0, 0.0, 0.0)[0]
    assert compare_numbers(0.0, 1e-16, 0.0, 1e-12)[0] and not compare_numbers(0.0, 1e-16, 0.0, 0.0)[0]
    assert compare_numbers(0.0, 0.0, 0.0, 0.0)[1:3] == (0.0, 0.0)


def test_compare_numbers_names_the_path_of_the_first_problem():
    ok, _, _, why = compare_numbers({"a": [1.0, {"b": 2.0}]}, {"a": [1.0, {"b": 9.0}]}, 1e-9, 0.0)
    assert not ok and why.startswith("$.a[1].b")
