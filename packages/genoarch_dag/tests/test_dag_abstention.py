"""Abstention is terminal: dependants of an abstaining stage become ABSTAINED with the upstream reason and never run (SF6 4.1, V03, NOV01)."""
import random

import pytest
from dag_helpers import add, make_runner, req
from genoarch_dag import AbstentionReason, RunStatus, StageRegistry, StageResult, StageStatus


def abstainer(reason="no_evidence_found", next_action="supply more evidence", used=None):
    return lambda ctx: StageResult.abstain(reason, detail="synthetic", next_action=next_action, credits_used=used)


def never(calls, name):
    def fn(ctx):
        calls.append(name)
        return StageResult.ok({f"{name}_out": 1})
    return fn


def abstaining_chain(calls):
    reg = StageRegistry()
    add(reg, "a", abstainer(), estimated_credits=2)
    add(reg, "b", never(calls, "b"), requires=["a_out"], estimated_credits=5)
    add(reg, "c", never(calls, "c"), requires=["b_out"], estimated_credits=5)
    return reg


def test_dependants_of_an_abstaining_stage_abstain_with_the_upstream_reason_and_never_run():
    calls = []
    rec = make_runner(abstaining_chain(calls)).run(req(["c"]))
    b, c = rec.stage("b"), rec.stage("c")
    assert calls == [] and rec.stage("a").abstention.reason is AbstentionReason.NO_EVIDENCE_FOUND
    for stage, via in ((b, ("a",)), (c, ("a", "b"))):
        assert stage.status is StageStatus.ABSTAINED and stage.abstention.reason is AbstentionReason.UPSTREAM_ABSTAINED
        assert (stage.abstention.origin_stage, stage.abstention.origin_reason, stage.abstention.via) == ("a", AbstentionReason.NO_EVIDENCE_FOUND, via)
        assert stage.abstention.next_action == "supply more evidence" and stage.attempts == [] and stage.output_hash is None
    assert "no_evidence_found" in b.abstention.detail and "'a'" in b.abstention.detail and "nothing was run" in b.abstention.detail


def test_nothing_is_charged_for_stages_that_never_ran():
    rec = make_runner(abstaining_chain([])).run(req(["c"]))
    assert rec.ledger["spent"] == 2 and [e["stage"] for e in rec.ledger["entries"]] == ["a", "a"]
    assert rec.stage("b").credits_reserved == rec.stage("c").credits_reserved == 0


def test_a_terminal_abstention_is_a_finished_run_not_a_failed_one():
    assert make_runner(abstaining_chain([])).run(req(["c"])).status is RunStatus.COMPLETE


def test_a_run_with_an_abstention_and_a_denial_is_partial():
    reg = abstaining_chain([])
    add(reg, "dear", estimated_credits=500)
    rec = make_runner(reg).run(req(["c", "dear"], ceiling=50))
    assert rec.status is RunStatus.PARTIAL


def test_the_abstaining_stage_keeps_its_output_and_a_propagated_one_has_none():
    runner = make_runner(abstaining_chain([]))
    rec = runner.run(req(["c"]))
    stored = runner.blobs.get(rec.stage("a").output_hash)
    assert stored["reason"] == "no_evidence_found" and stored["next_action"] == "supply more evidence" and rec.stage("b").output_hash is None


def test_an_independent_branch_still_runs():
    calls = []
    reg = abstaining_chain(calls)
    add(reg, "other", never(calls, "other"))
    rec = make_runner(reg).run(req(["c", "other"]))
    assert calls == ["other"] and rec.stage("other").status is StageStatus.SUCCEEDED


def test_an_abstained_upstream_outranks_a_failed_one_and_a_skipped_one():
    reg = StageRegistry()
    add(reg, "abst", abstainer())
    add(reg, "bad", lambda ctx: (_ for _ in ()).throw(ValueError("x")))
    add(reg, "no_value", lambda ctx: StageResult.ok({"no_value_out": None}))
    add(reg, "gone", requires=["no_value_out"])
    add(reg, "join_bad", requires=["abst_out", "bad_out"])
    add(reg, "join_skip", requires=["abst_out", "gone_out"])
    add(reg, "bad_skip", requires=["bad_out", "gone_out"])
    rec = make_runner(reg).run(req(["join_bad", "join_skip", "bad_skip"]))
    assert rec.stage("gone").status is StageStatus.SKIPPED
    assert rec.stage("join_bad").status is StageStatus.ABSTAINED and rec.stage("join_skip").status is StageStatus.ABSTAINED
    assert rec.stage("bad_skip").status is StageStatus.BLOCKED


def test_a_stage_that_the_plan_already_skips_stays_skipped_even_if_another_input_abstains():
    reg = StageRegistry()
    add(reg, "abst", abstainer())
    add(reg, "join", requires=["abst_out", "ext"])
    rec = make_runner(reg).run(req(["abst", "join"]))
    assert rec.stage("join").status is StageStatus.SKIPPED and rec.stage("join").skip.code.value == "input_unavailable"


def test_with_two_abstaining_upstreams_the_detail_names_both_and_the_first_one_is_the_origin():
    reg = StageRegistry()
    add(reg, "x", abstainer("below_threshold"))
    add(reg, "y", abstainer("ambiguous_mapping"))
    add(reg, "z", requires=["x_out", "y_out"])
    z = make_runner(reg).run(req(["z"])).stage("z")
    assert "'x'" in z.abstention.detail and "'y'" in z.abstention.detail
    assert z.abstention.origin_stage == "x" and z.abstention.origin_reason is AbstentionReason.BELOW_THRESHOLD


def test_units_may_change_between_stages_and_the_abstention_still_stops_the_cascade():
    reg = StageRegistry()
    add(reg, "variant_level", abstainer("input_out_of_domain"), unit="variant")
    add(reg, "gene_level", requires=["variant_level_out"], unit="gene")
    add(reg, "case_level", requires=["gene_level_out"], unit="case")
    rec = make_runner(reg).run(req(["case_level"]))
    assert [(s.stage, s.unit, s.status.value) for s in rec.stage_runs] == [
        ("variant_level", "variant", "ABSTAINED"), ("gene_level", "gene", "ABSTAINED"), ("case_level", "case", "ABSTAINED")]
    assert rec.stage("case_level").abstention.origin_reason is AbstentionReason.INPUT_OUT_OF_DOMAIN


def test_an_abstention_is_never_served_from_the_cache():
    calls = []

    def fn(ctx):
        calls.append(1)
        return StageResult.abstain("no_evidence_found")

    reg = StageRegistry()
    add(reg, "a", fn)
    runner = make_runner(reg)
    runner.run(req(["a"]))
    again = runner.run(req(["a"]))
    assert calls == [1, 1] and again.stage("a").cache_hit is False


@pytest.mark.parametrize("seed", range(30))
def test_random_dags_nothing_downstream_of_an_abstention_runs(seed):
    rng = random.Random(seed)
    n = rng.randint(2, 9)
    parents = {i: sorted(rng.sample(range(i), rng.randint(0, min(i, 3)))) for i in range(n)}
    abstains = {i: rng.choice(["no_evidence_found", "below_threshold", "ambiguous_mapping", "sequence_too_long"]) for i in range(n) if rng.random() < 0.25}
    calls, reg = [], StageRegistry()
    for i in range(n):
        fn = abstainer(abstains[i]) if i in abstains else never(calls, f"s{i}")
        add(reg, f"s{i}", (lambda ctx, f=fn, i=i: (calls.append(f"s{i}"), f(ctx))[1]), requires=[f"s{p}_out" for p in parents[i]])
    rec = make_runner(reg).run(req([f"s{i}" for i in range(n)]))

    def ancestors(i):
        seen, stack = set(), list(parents[i])
        while stack:
            p = stack.pop()
            if p not in seen:
                seen.add(p)
                stack.extend(parents[p])
        return seen

    for i in range(n):
        stage = rec.stage(f"s{i}")
        tainted = any(a in abstains for a in ancestors(i))
        if tainted:
            assert stage.status is StageStatus.ABSTAINED and stage.abstention.reason is AbstentionReason.UPSTREAM_ABSTAINED and f"s{i}" not in calls
            via = stage.abstention.via
            assert via and stage.abstention.origin_stage == via[0] and via[-1] in {f"s{p}" for p in parents[i]}
            assert all(f"{via[k]}_out" in reg.get(via[k + 1]).requires for k in range(len(via) - 1))
            origin = rec.stage(stage.abstention.origin_stage)
            assert origin.abstention.reason is not AbstentionReason.UPSTREAM_ABSTAINED and origin.abstention.reason is stage.abstention.origin_reason
        elif i in abstains:
            assert stage.status is StageStatus.ABSTAINED and stage.abstention.reason.value == abstains[i] and f"s{i}" in calls
        else:
            assert stage.status is StageStatus.SUCCEEDED and f"s{i}" in calls
    assert rec.status is RunStatus.COMPLETE
