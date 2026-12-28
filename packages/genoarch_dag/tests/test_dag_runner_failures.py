"""Failure injection: retry with backoff, timeout, preemption, cancellation and the ledger that must balance through all of them."""
import random

import pytest
from dag_helpers import add, make_runner, req, scripted
from genoarch_dag import (
    AttemptStatus,
    BackoffPolicy,
    CancelToken,
    FailureClass,
    InfrastructureError,
    PreemptedError,
    RunStatus,
    SkipCode,
    StageCancelled,
    StageFailure,
    StageRegistry,
    StageResult,
    StageStatus,
    StageTimeoutError,
    parse_iso_utc,
)


def one_stage(steps, *, credits=2, produces=("a_out",), seen=None, **options):
    """A registry with one seeded stage ``a`` that follows ``steps``."""
    reg = StageRegistry()
    add(reg, "a", scripted(list(steps), produces, seen), produces=produces, uses_seed=True, estimated_credits=credits, **options)
    return reg


def infra(code="upstream_5xx", **kw):
    return InfrastructureError("worker lost", code=code, **kw)


# ---- infrastructure failures: retry with backoff, same group, refunded -----------------------------------------------------------------------
def test_an_infrastructure_failure_is_refunded_and_retried_in_the_same_attempt_group_with_the_same_seed():
    seen = []
    runner = make_runner(one_stage([infra()], seen=seen))
    rec = runner.run(req(["a"]))
    a = rec.stage("a")
    assert a.status is StageStatus.SUCCEEDED and [x.status for x in a.attempts] == [AttemptStatus.FAILED, AttemptStatus.SUCCEEDED]
    assert len({(group, seed, key) for _, group, seed, key in seen}) == 1 and [s[0] for s in seen] == [1, 2]
    first = a.attempts[0]
    assert (first.failure_class, first.code, first.refunded, first.credits_used) == (FailureClass.INFRASTRUCTURE, "upstream_5xx", True, 0)
    assert rec.ledger["refunded"] == 2 and rec.ledger["spent"] == 2 and rec.ledger["held"] == 0
    assert a.credits_settled == 2 and a.failure is None


def test_the_first_backoff_waits_between_five_and_fifteen_seconds_and_nothing_really_sleeps():
    runner = make_runner(one_stage([infra()]))
    rec = runner.run(req(["a"]))
    waited = runner.clock.sleeps
    assert waited == [rec.stage("a").attempts[0].backoff_s] and 5.0 <= waited[0] < 15.0 and rec.stage("a").attempts[1].backoff_s is None


def test_backoff_doubles_and_is_capped_at_three_hundred_seconds():
    runner = make_runner(one_stage([infra()] * 9, max_attempts=10))
    rec = runner.run(req(["a"]))
    waits = runner.clock.sleeps
    assert len(waits) == 9 and rec.stage("a").status is StageStatus.SUCCEEDED
    for n, wait in enumerate(waits, start=1):
        base = min(2**n * 5, 300)
        assert 0.5 * base <= wait < 1.5 * base
    assert max(waits) < 450.0


def test_retry_after_replaces_the_computed_delay_and_is_clamped():
    exact = make_runner(one_stage([infra(retry_after_s=42)]))
    exact.run(req(["a"]))
    assert exact.clock.sleeps == [42.0]
    huge = make_runner(one_stage([infra(retry_after_s=10**9)]))
    huge.run(req(["a"]))
    assert huge.clock.sleeps == [3600.0]
    custom = make_runner(one_stage([infra(retry_after_s=500)]), backoff=BackoffPolicy(retry_after_cap_s=100))
    custom.run(req(["a"]))
    assert custom.clock.sleeps == [100.0]


def test_the_sleeper_is_injectable_and_receives_each_backoff():
    waited = []
    runner = make_runner(one_stage([infra(), infra()]), sleeper=waited.append)
    runner.run(req(["a"]))
    assert len(waited) == 2 and runner.clock.sleeps == []


def test_jitter_is_deterministic_so_equal_runs_wait_equally():
    waits = []
    for _ in range(2):
        runner = make_runner(one_stage([infra(), infra()]))
        runner.run(req(["a"]))
        waits.append(runner.clock.sleeps)
    assert waits[0] == waits[1]


def test_exhausted_retries_fail_the_stage_refund_everything_and_block_dependants():
    reg = one_stage([infra()] * 5)
    add(reg, "b", requires=["a_out"])
    runner = make_runner(reg)
    rec = runner.run(req(["b"]))
    a, b = rec.stage("a"), rec.stage("b")
    assert a.status is StageStatus.FAILED and (a.failure.failure_class, a.failure.retryable, a.failure.code, a.failure.attempts) == (
        FailureClass.INFRASTRUCTURE, True, "upstream_5xx", 3)
    assert len(runner.clock.sleeps) == 2 and all(x.refunded for x in a.attempts) and a.credits_settled == 0
    assert (rec.ledger["spent"], rec.ledger["refunded"], rec.ledger["held"]) == (0, 6, 0)
    assert b.status is StageStatus.BLOCKED and b.blocked_by == [{"stage": "a", "status": "FAILED", "class": "infrastructure"}]
    assert b.attempts == [] and rec.status is RunStatus.FAILED


def test_max_attempts_one_means_no_retry_even_for_infrastructure_failures():
    runner = make_runner(one_stage([infra()], max_attempts=1))
    rec = runner.run(req(["a"]))
    assert rec.stage("a").status is StageStatus.FAILED and len(rec.stage("a").attempts) == 1 and runner.clock.sleeps == []


@pytest.mark.parametrize("exc,idempotent,tries", [
    (ValueError("x"), False, 1), (ValueError("x"), True, 3),
    (StageFailure("x", code="my_code"), False, 1), (StageFailure("x", code="my_code"), True, 3),
    (StageTimeoutError("x"), False, 1), (StageTimeoutError("x"), True, 3),
    (InfrastructureError("x"), False, 3), (InfrastructureError("x"), True, 3),
])
def test_only_retryable_failure_classes_are_retried(exc, idempotent, tries):
    reg = one_stage([exc] * 5, idempotent=idempotent)
    rec = make_runner(reg).run(req(["a"]))
    assert len(rec.stage("a").attempts) == tries and rec.stage("a").status is StageStatus.FAILED
    assert rec.stage("a").failure.attempts == tries


def test_a_stage_error_is_reported_as_not_retryable_unless_the_stage_is_idempotent():
    plain = make_runner(one_stage([ValueError("x")])).run(req(["a"]))
    idem = make_runner(one_stage([ValueError("x")] * 5, idempotent=True)).run(req(["a"]))
    assert plain.stage("a").failure.retryable is False and idem.stage("a").failure.retryable is True
    assert plain.stage("a").failure.code == "unhandled_ValueError" and plain.stage("a").attempts[0].refunded


def test_a_custom_stage_failure_keeps_its_code_and_a_default_code_is_the_class():
    coded = make_runner(one_stage([StageFailure("x", code="bad_input_shape")])).run(req(["a"]))
    plain = make_runner(one_stage([StageFailure("x")])).run(req(["a"]))
    assert coded.stage("a").failure.code == "bad_input_shape" and plain.stage("a").failure.code == "stage_error"


def test_every_retry_reuses_the_idempotency_key_and_seed_but_stages_differ():
    seen = []
    reg = one_stage([infra(), infra()], seen=seen)
    add(reg, "b", scripted([], ("b_out",), seen), produces=("b_out",), uses_seed=True)
    rec = make_runner(reg).run(req(["a", "b"]))
    first = {(g, s, k) for _, g, s, k in seen[:3]}
    assert len(first) == 1 and seen[3][3] != seen[0][3] and seen[3][2] != seen[0][2]
    assert rec.stage("a").idempotency_key == seen[0][3]


# ---- timeouts and leases ---------------------------------------------------------------------------------------------------------------------
def test_a_stage_that_overruns_its_timeout_is_a_timeout_failure_and_refunded():
    rec = make_runner(one_stage([65], timeout_s=60)).run(req(["a"]))
    a = rec.stage("a")
    assert a.status is StageStatus.FAILED and a.failure.failure_class is FailureClass.TIMEOUT and a.failure.code == "stage_timeout"
    assert a.attempts[0].refunded and a.failure.retryable is False and rec.ledger["spent"] == 0


def test_a_timeout_is_retried_only_for_an_idempotent_stage():
    rec = make_runner(one_stage([65], timeout_s=60, idempotent=True)).run(req(["a"]))
    assert rec.stage("a").status is StageStatus.SUCCEEDED and rec.stage("a").attempts[0].failure_class is FailureClass.TIMEOUT


def test_the_timeout_boundary_is_inclusive_and_the_lease_boundary_too():
    ok = make_runner(one_stage([60], timeout_s=60)).run(req(["a"]))
    edge = make_runner(one_stage([120], timeout_s=60)).run(req(["a"]))
    assert ok.stage("a").status is StageStatus.SUCCEEDED
    assert edge.stage("a").attempts[0].failure_class is FailureClass.TIMEOUT


def test_a_result_that_arrives_after_the_lease_is_discarded_as_an_infrastructure_failure():
    runner = make_runner(one_stage([121], timeout_s=60))
    rec = runner.run(req(["a"]))
    a = rec.stage("a")
    assert a.attempts[0].failure_class is FailureClass.INFRASTRUCTURE and a.attempts[0].code == "lease_expired" and a.attempts[0].refunded
    assert a.status is StageStatus.SUCCEEDED and len(runner.clock.sleeps) == 1


def test_the_lease_is_the_timeout_plus_sixty_seconds():
    rec = make_runner(one_stage([], timeout_s=90)).run(req(["a"]))
    attempt = rec.stage("a").attempts[0]
    assert parse_iso_utc(attempt.lease_until) - parse_iso_utc(attempt.started_at) == 150


def test_a_stage_that_reports_its_own_timeout_is_a_timeout_failure():
    rec = make_runner(one_stage([StageTimeoutError("slow", code="model_slow")])).run(req(["a"]))
    assert rec.stage("a").failure.failure_class is FailureClass.TIMEOUT and rec.stage("a").failure.code == "model_slow"


# ---- preemption ------------------------------------------------------------------------------------------------------------------------------
def test_a_preempted_try_is_requeued_in_the_same_group_without_consuming_an_attempt_or_waiting():
    seen = []
    runner = make_runner(one_stage([PreemptedError("evicted")], seen=seen, max_attempts=1))
    rec = runner.run(req(["a"]))
    a = rec.stage("a")
    assert a.status is StageStatus.SUCCEEDED and [(x.attempt, x.try_no, x.status) for x in a.attempts] == [
        (1, 1, AttemptStatus.PREEMPTED), (1, 2, AttemptStatus.SUCCEEDED)]
    assert runner.clock.sleeps == [] and a.attempts[0].refunded and a.attempts[0].failure_class is FailureClass.PREEMPTED
    assert len({(g, s, k) for _, g, s, k in seen}) == 1
    assert [h["status"] for h in a.history] == ["READY", "RUNNING", "READY", "RUNNING", "SUCCEEDED"]


def test_three_preemptions_are_survived_and_the_fourth_fails_the_stage():
    survived = make_runner(one_stage([PreemptedError()] * 3)).run(req(["a"]))
    failed = make_runner(one_stage([PreemptedError()] * 4)).run(req(["a"]))
    assert survived.stage("a").status is StageStatus.SUCCEEDED and len(survived.stage("a").attempts) == 4
    a = failed.stage("a")
    assert a.status is StageStatus.FAILED and (a.failure.failure_class, a.failure.code, a.failure.retryable, a.failure.attempts) == (
        FailureClass.PREEMPTED, "preempted_limit", False, 0)
    assert len(a.attempts) == 4 and failed.ledger["spent"] == 0 and failed.ledger["held"] == 0


@pytest.mark.parametrize("limit,preemptions,final", [(0, 1, "FAILED"), (1, 1, "SUCCEEDED"), (1, 2, "FAILED"), (5, 5, "SUCCEEDED"), (5, 6, "FAILED")])
def test_the_preemption_limit_is_configurable(limit, preemptions, final):
    rec = make_runner(one_stage([PreemptedError()] * preemptions), max_preemptions=limit).run(req(["a"]))
    assert rec.stage("a").status.value == final


def test_preemptions_and_infrastructure_failures_count_separately():
    steps = [PreemptedError(), infra(), PreemptedError(), infra()]
    rec = make_runner(one_stage(steps)).run(req(["a"]))
    a = rec.stage("a")
    assert [(x.attempt, x.try_no) for x in a.attempts] == [(1, 1), (1, 2), (2, 3), (2, 4), (3, 5)]
    assert a.status is StageStatus.SUCCEEDED


# ---- cancellation ----------------------------------------------------------------------------------------------------------------------------
def chain3(fns=None):
    reg = StageRegistry()
    fns = fns or {}
    previous = None
    for name in ("a", "b", "c"):
        add(reg, name, fns.get(name), requires=[previous] if previous else [], estimated_credits=3)
        previous = f"{name}_out"
    return reg


def test_a_cancel_set_before_the_run_starts_cancels_the_first_stage_and_skips_the_rest():
    token = CancelToken()
    token.cancel("user asked")
    runner = make_runner(chain3())
    rec = runner.run(req(["c"]), cancel=token)
    assert [rec.stage(n).status for n in "abc"] == [StageStatus.CANCELLED, StageStatus.SKIPPED, StageStatus.SKIPPED]
    assert [rec.stage(n).skip.code for n in "bc"] == [SkipCode.CANCELLED, SkipCode.CANCELLED] and rec.stage("c").skip.origin_stage == "a"
    assert rec.status is RunStatus.CANCELLED and rec.cancel["reason"] == "user asked" and rec.ledger["spent"] == 0 and rec.stage("a").attempts == []


def test_a_cancel_that_arrives_while_a_stage_runs_lets_a_stage_that_completes_keep_its_result():
    token = CancelToken()

    def a_fn(ctx):
        token.cancel("user")
        return StageResult.ok({"a_out": 1})

    rec = make_runner(chain3({"a": a_fn})).run(req(["c"]), cancel=token)
    a = rec.stage("a")
    assert a.status is StageStatus.SUCCEEDED and [h["status"] for h in a.history] == ["READY", "RUNNING", "CANCELLING", "SUCCEEDED"]
    assert rec.stage("b").status is StageStatus.CANCELLED and rec.stage("c").skip.code is SkipCode.CANCELLED and rec.stage("c").skip.origin_stage == "b"
    assert rec.status is RunStatus.CANCELLED and rec.ledger["spent"] == 3


def test_a_stage_that_stops_on_request_is_cancelled_and_charged_for_the_work_it_did():
    token = CancelToken()

    def a_fn(ctx):
        token.cancel("user")
        assert ctx.cancel_requested() is True
        raise StageCancelled(credits_used=1)

    rec = make_runner(chain3({"a": a_fn})).run(req(["c"]), cancel=token)
    a = rec.stage("a")
    assert a.status is StageStatus.CANCELLED and [h["status"] for h in a.history] == ["READY", "RUNNING", "CANCELLING", "CANCELLED"]
    assert a.attempts[0].status is AttemptStatus.CANCELLED and a.credits_settled == 1 and rec.ledger["spent"] == 1 and rec.ledger["held"] == 0
    assert rec.stage("b").skip.code is SkipCode.CANCELLED and rec.stage("b").skip.origin_stage == "a"


def test_the_charge_for_a_cancelled_stage_never_passes_its_hold():
    token = CancelToken()

    def a_fn(ctx):
        token.cancel("user")
        raise StageCancelled(credits_used=50)

    rec = make_runner(chain3({"a": a_fn})).run(req(["a"]), cancel=token)
    assert rec.stage("a").credits_settled == 3 and rec.ledger["spent"] == 3


def test_a_stage_that_claims_cancellation_without_a_request_has_failed():
    def a_fn(ctx):
        raise StageCancelled(credits_used=0)

    rec = make_runner(chain3({"a": a_fn})).run(req(["a"]))
    assert rec.stage("a").status is StageStatus.FAILED and rec.stage("a").failure.code == "cancelled_without_request" and rec.status is RunStatus.FAILED


def test_a_cancel_during_the_backoff_wait_cancels_the_stage_before_the_next_try():
    token = CancelToken()
    reg = StageRegistry()
    add(reg, "a", scripted([infra()], ("a_out",)), estimated_credits=2)
    rec = make_runner(reg, sleeper=lambda s: token.cancel("during backoff")).run(req(["a"]), cancel=token)
    a = rec.stage("a")
    assert a.status is StageStatus.CANCELLED and len(a.attempts) == 1 and a.attempts[0].refunded and rec.ledger["held"] == 0
    assert [h["status"] for h in a.history] == ["READY", "RUNNING", "READY", "CANCELLED"] and rec.status is RunStatus.CANCELLED


def test_a_failure_that_coincides_with_a_cancel_is_a_cancellation_not_a_retry():
    token = CancelToken()

    def a_fn(ctx):
        token.cancel("user")
        raise infra()

    runner = make_runner(chain3({"a": a_fn}))
    rec = runner.run(req(["a"]), cancel=token)
    a = rec.stage("a")
    assert a.status is StageStatus.CANCELLED and a.attempts[0].status is AttemptStatus.CANCELLED and a.attempts[0].refunded and runner.clock.sleeps == []
    assert rec.ledger["spent"] == 0


def test_the_first_cancel_reason_is_kept_and_a_run_without_a_cancel_has_none():
    token = CancelToken()
    token.cancel("first")
    token.cancel("second")
    assert token.reason == "first" and token.is_set
    rec = make_runner(chain3()).run(req(["a"]))
    assert rec.cancel is None and "cancel" not in rec.to_dict()


def test_a_cancel_does_not_touch_stages_that_already_finished():
    token = CancelToken()

    def b_fn(ctx):
        token.cancel("user")
        raise StageCancelled(credits_used=0)

    rec = make_runner(chain3({"b": b_fn})).run(req(["c"]), cancel=token)
    assert [rec.stage(n).status.value for n in "abc"] == ["SUCCEEDED", "CANCELLED", "SKIPPED"] and rec.stage("a").output_hash is not None


# ---- run status after failures ---------------------------------------------------------------------------------------------------------------
def test_run_status_is_partial_when_an_independent_branch_survives_a_failure():
    reg = one_stage([ValueError("x")])
    add(reg, "other")
    rec = make_runner(reg).run(req(["a", "other"]))
    assert rec.status is RunStatus.PARTIAL and rec.stage("other").status is StageStatus.SUCCEEDED


def test_run_status_is_failed_when_nothing_finished():
    rec = make_runner(one_stage([ValueError("x")])).run(req(["a"]))
    assert rec.status is RunStatus.FAILED


# ---- the ledger balances through any mix of failures -----------------------------------------------------------------------------------------
def random_steps(rng):
    pool = [lambda: infra(), lambda: PreemptedError(), lambda: ValueError("x"), lambda: StageTimeoutError(), lambda: 65, lambda: 130, lambda: "ok"]
    return [rng.choice(pool)() for _ in range(rng.randint(0, 7))]


@pytest.mark.parametrize("seed", range(40))
def test_random_failure_scripts_keep_every_invariant(seed):
    rng = random.Random(seed)
    steps = random_steps(rng)
    options = {"max_attempts": rng.randint(1, 4), "idempotent": rng.random() < 0.5, "timeout_s": 60}
    credits = rng.randint(0, 5)
    runner = make_runner(one_stage(steps, credits=credits, **options), max_preemptions=rng.randint(0, 4))
    rec = runner.run(req(["a"]))
    a = rec.stage("a")
    assert rec.ledger["held"] == 0 and rec.ledger["spent"] == sum(x.credits_used for x in a.attempts) == a.credits_settled
    assert [x.try_no for x in a.attempts] == list(range(1, len(a.attempts) + 1))
    assert all(x.credits_used == 0 for x in a.attempts if x.refunded) and len({x.attempt_group for x in a.attempts}) == 1
    assert all(x.attempt <= options["max_attempts"] for x in a.attempts)
    assert [x.attempt for x in a.attempts] == sorted(x.attempt for x in a.attempts)
    assert (a.status is StageStatus.SUCCEEDED) == (a.attempts[-1].status is AttemptStatus.SUCCEEDED)
    assert (a.status is StageStatus.FAILED) == (a.failure is not None)
    assert rec.ledger["refunded"] == credits * sum(1 for x in a.attempts if x.refunded)
    assert len(runner.clock.sleeps) == sum(1 for x in a.attempts if x.backoff_s is not None)
    assert a.status in (StageStatus.SUCCEEDED, StageStatus.FAILED)
