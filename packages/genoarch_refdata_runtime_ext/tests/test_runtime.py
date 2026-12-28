"""SF6 runtime tests: limiter (F6-04), cache (F6-05), meter and preview (F6-06, F6-07), profiles (F6-09), claims (F6-01), determinism (F6-10), replay policy
(F6-11)."""

from __future__ import annotations

import csv
import threading

import pytest
from genoarch_dag import FakeClock, StageStatus
from genoarch_refdata_runtime_ext import (
    AnalysisProfile,
    ClaimTable,
    DeterminismSpec,
    KeyRuleViolation,
    KillSwitch,
    LeaseLost,
    NeverFetched,
    ProfileStore,
    ServerCallRefused,
    Settings,
    SharedLimiter,
    SingleFlightCache,
    UpstreamError,
    balance_issues,
    charge_for,
    classify_upstream,
    compare_outputs,
    derive_seeds,
    dispatch_check,
    entry_id,
    estimate_case,
    events_from_record,
    execute_replay,
    partition_for,
    plan_retry,
    preview,
    probe,
    replay_policy,
    resolve,
    resolve_edge,
)
from genoarch_refdata_runtime_ext.claims import AlreadyTerminal
from genoarch_refdata_runtime_ext.edges import ON_UPSTREAM, RetryRefused, next_attempt_group
from genoarch_refdata_runtime_ext.pins import MemoryHoldings
from genoarch_refdata_runtime_ext.profiles import PROFILE_CODES, ProfileRefused, profile_issues, request_fields
from genoarch_refdata_runtime_ext.worked_example import run
from genoarch_schema import map_wes_state
from genoarch_schema.runs import WES_STATE_TABLE, WesState

from ._helpers import FIXTURES, load_json, registry_of, request_of, resource_dict

# ---------------------------------------------------------------- F6-04 limiter


def test_bucket_grants_the_burst_then_makes_callers_wait():
    clock = FakeClock()
    limiter = SharedLimiter(clock)
    assert all(limiter.acquire("ensembl_rest").allowed for _ in range(8))
    nxt = limiter.acquire("ensembl_rest")
    assert nxt.allowed is False and nxt.wait_s == pytest.approx(0.125)
    clock.advance(0.125)
    assert limiter.acquire("ensembl_rest").allowed


def test_429_halves_the_rate_retry_after_wins_and_recovery_is_additive():
    clock = FakeClock()
    limiter = SharedLimiter(clock)
    limiter.report_response("ensembl_rest", 429, retry_after_s=5.0)
    assert limiter.rate("ensembl_rest") == 4.0
    held = limiter.acquire("ensembl_rest")
    assert held.allowed is False and held.reason == "retry_after" and held.wait_s == pytest.approx(5.0)
    clock.advance(5.0)
    assert limiter.acquire("ensembl_rest").allowed
    limiter.report_response("ensembl_rest", 200)
    assert limiter.rate("ensembl_rest") == pytest.approx(4.8)
    for _ in range(10):
        limiter.report_response("ensembl_rest", 200)
    assert limiter.rate("ensembl_rest") == 8.0  # never above the configured rate


def test_rate_never_falls_below_the_floor():
    limiter = SharedLimiter(FakeClock(), settings=Settings(kill_switch_on_block=False))
    for _ in range(20):
        limiter.report_response("ensembl_rest", 429)
    assert limiter.rate("ensembl_rest") == pytest.approx(8.0 / 64)


def test_repeated_429_raises_alerts_and_the_kill_switch_stops_calls():
    seen = []
    limiter = SharedLimiter(FakeClock(), alert_sink=seen.append)
    for _ in range(3):
        limiter.report_response("ncbi_eutils", 429)
    assert [a.code for a in seen][-2:] == ["LIMITER_BLOCKED", "LIMITER_KILLED"]
    with pytest.raises(ServerCallRefused):
        limiter.acquire("ncbi_eutils")
    limiter.revive("ncbi_eutils")
    assert limiter.acquire("ncbi_eutils").allowed
    assert all("variant" not in a.message and "user" not in a.message for a in seen)


def test_kill_switch_setting_changes_the_outcome():
    """DEFAULT_ASSUMED F6-04: another value of kill_switch_on_block leaves the resource open after repeated 429 answers."""
    limiter = SharedLimiter(FakeClock(), settings=Settings(kill_switch_on_block=False))
    for _ in range(5):
        limiter.report_response("ncbi_eutils", 429)
    limiter.clock.advance(60)
    assert limiter.acquire("ncbi_eutils").allowed


def test_browser_direct_resource_is_refused_server_side():
    with pytest.raises(ServerCallRefused):
        SharedLimiter(FakeClock()).acquire("gnomad")


def test_daily_cap_and_unknown_resource():
    clock = FakeClock()
    limiter = SharedLimiter(clock)
    for _ in range(1000):
        limiter.wait_acquire("openfda")
    assert limiter.acquire("openfda").reason == "daily_cap"
    with pytest.raises(KeyError):
        limiter.acquire("no_such_resource")


def test_limiter_table_names_resources_only():
    rows = SharedLimiter(FakeClock()).table()
    assert {r["resource"] for r in rows} == {"ensembl_rest", "ncbi_eutils", "openfda", "gnomad"} and all(r["placeholder"] for r in rows)


def test_the_ncbi_default_is_three_requests_a_second_without_a_key():
    # VER20-58-2: F6-04 (SF6 section 3): 3 per second per IP, 10 only with a registered key. A change of the default must fail a test.
    from genoarch_refdata_runtime_ext.limiter import DEFAULT_LIMITS

    assert (DEFAULT_LIMITS["ncbi_eutils"].rate_per_s, DEFAULT_LIMITS["ncbi_eutils"].burst) == (3.0, 3.0)
    limiter = SharedLimiter(FakeClock())
    granted = [limiter.acquire("ncbi_eutils").allowed for _ in range(4)]
    assert granted == [True, True, True, False]


def test_limiter_is_shared_across_threads_without_over_granting():
    clock = FakeClock()
    limiter = SharedLimiter(clock)
    granted = []

    def worker():
        for _ in range(10):
            if limiter.acquire("ensembl_rest").allowed:
                granted.append(1)

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(granted) == 8  # the burst, no more, though 80 calls were tried at one instant


# ---------------------------------------------------------------- F6-05 cache


def test_hundred_identical_requests_make_one_upstream_call():
    clock = FakeClock()
    cache = SingleFlightCache(clock, SharedLimiter(clock))
    calls = []

    def fetch():
        calls.append(1)
        return {"v": 1}

    sources = [cache.get_or_fetch("ensembl.rest.lookup", "r1", {"gene": "SYNTHGENE1"}, "A", fetch, limiter_resource="ensembl_rest").source for _ in range(100)]
    assert len(calls) == 1 == cache.upstream_calls and sources.count("hit") == 99


def test_concurrent_identical_requests_share_one_flight():
    clock = FakeClock()
    cache = SingleFlightCache(clock)
    started, release = threading.Event(), threading.Event()
    calls, results = [], []

    def fetch():
        calls.append(1)
        started.set()
        release.wait(5)
        return "value"

    def worker():
        results.append(cache.get_or_fetch("res", "v1", {"gene": "SYNTHGENE1"}, "A", fetch).source)

    first = threading.Thread(target=worker)
    first.start()
    started.wait(5)
    others = [threading.Thread(target=worker) for _ in range(19)]
    for t in others:
        t.start()
    release.set()
    for t in [first, *others]:
        t.join()
    assert len(calls) == 1 and len(results) == 20 and results.count("fetched") == 1


@pytest.mark.parametrize(
    "licence_class,blocker,partition,persists,exported",
    [
        ("A", False, "persistent", True, True),
        ("B", False, "persistent", True, True),
        ("C", False, "apart", True, False),
        ("D", False, "request", False, False),
        ("U", False, "request", False, False),
    ],
)
def test_licence_class_decides_where_a_response_lives(licence_class, blocker, partition, persists, exported):
    cache = SingleFlightCache(FakeClock())
    assert partition_for(licence_class, blocker) == partition
    cache.get_or_fetch("res", "v1", {"gene": "SYNTHGENE1"}, licence_class, lambda: "x")
    assert (len(cache.table_rows()) == 1) is persists and (len(cache.export_persistent()) == 1) is exported


def test_blocker_is_never_fetched_and_unknown_class_fails_closed():
    cache = SingleFlightCache(FakeClock())
    with pytest.raises(NeverFetched):
        cache.get_or_fetch("res", "v1", {"gene": "G"}, "A", lambda: 1, blocker=True)
    assert partition_for("Z") == "request"
    assert cache.upstream_calls == 0


@pytest.mark.parametrize(
    "params", [{"variant": "x"}, {"user_id": "u"}, {"case_text": "t"}, {"q": "1-100-A-T"}, {"q": "c.123A>T"}, {"q": ["NM_000001.1:c.5G>A"]}, {"HGVS": "x"}]
)
def test_keys_never_hold_variants_users_or_case_text(params):
    with pytest.raises(KeyRuleViolation):
        entry_id("res", "v1", params)


def test_gene_symbols_and_release_names_are_allowed_and_the_version_is_part_of_the_key():
    assert entry_id("res", "v1", {"gene": "SYNTHGENE1"}) != entry_id("res", "v2", {"gene": "SYNTHGENE1"})
    assert entry_id("res", "v1", {"a": 1, "b": 2}) == entry_id("res", "v1", {"b": 2, "a": 1})


def test_stale_answer_on_upstream_error_carries_its_age_and_otherwise_raises():
    clock = FakeClock()
    cache = SingleFlightCache(clock, ttl_s=10)
    cache.get_or_fetch("res", "v1", {"gene": "G"}, "A", lambda: "old")
    clock.advance(100)

    def failing():
        raise UpstreamError(503)

    result = cache.get_or_fetch("res", "v1", {"gene": "G"}, "A", failing)
    assert (result.value, result.source, result.stale, result.age_s) == ("old", "stale", True, 100.0)
    with pytest.raises(UpstreamError):
        cache.get_or_fetch("res", "v1", {"gene": "OTHER"}, "A", failing)


def test_a_429_through_the_cache_feeds_the_limiter():
    clock = FakeClock()
    limiter = SharedLimiter(clock)
    cache = SingleFlightCache(clock, limiter)

    def failing():
        raise UpstreamError(429, 2.0)

    with pytest.raises(UpstreamError):
        cache.get_or_fetch("res", "v1", {"gene": "G"}, "A", failing, limiter_resource="ensembl_rest")
    assert limiter.rate("ensembl_rest") == 4.0


# ---------------------------------------------------------------- F6-06, F6-07 meter and preview


@pytest.mark.parametrize(
    "status,measured,reserved,kwargs,expected",
    [
        ("SUCCEEDED", 5, 10, {}, 5),
        ("SUCCEEDED", 15, 10, {}, 10),
        ("ABSTAINED", 4, 10, {}, 4),
        ("ABSTAINED", 4, 10, {"propagated_abstention": True}, 0),
        ("DENIED", 4, 10, {}, 0),
        ("FAILED", 4, 10, {}, 0),
        ("CANCELLED", 4, 10, {}, 4),
        ("CANCELLED", 4, 10, {"platform_side_stop": True}, 0),
        ("SKIPPED", 4, 10, {}, 0),
        ("BLOCKED", 4, 10, {}, 0),
    ],
)
def test_charge_rules(status, measured, reserved, kwargs, expected):
    assert charge_for(status, measured, reserved, **kwargs) == expected


def test_charge_refuses_negative_and_unknown():
    with pytest.raises(ValueError):
        charge_for("SUCCEEDED", -1, 1)
    with pytest.raises(ValueError):
        charge_for("RUNNING", 1, 1)


def test_ledger_balances_on_the_spec_example_run_record_and_breaks_when_altered():
    record = load_json("synthetic_run_record.synthetic.json")
    record = {**record, "ledger": {"spent": sum(e.credits_settled for e in events_from_record(record)), "held": 0, "ceiling": 120}}
    assert balance_issues(record) == []
    assert {i.code for i in balance_issues({**record, "ledger": {**record["ledger"], "spent": 99, "held": 3}})} >= {"METER_SPENT_MISMATCH", "METER_HOLD_OPEN"}
    assert "METER_OVER_CEILING" in {i.code for i in balance_issues({**record, "ledger": {**record["ledger"], "ceiling": 1}})}


def test_meter_flags_charged_denied_stage_and_over_reserved_stage():
    record = {
        "run_id": "r",
        "stage_runs": [
            {"stage": "a", "status": "DENIED", "credits": {"reserved": 2, "settled": 1}},
            {"stage": "b", "status": "SUCCEEDED", "credits": {"reserved": 1, "settled": 2}},
        ],
        "ledger": {"spent": 3, "held": 0, "ceiling": 10},
    }
    assert {i.code for i in balance_issues(record)} == {"METER_CHARGED_NON_RESULT", "METER_OVER_RESERVED"}


@pytest.mark.parametrize("tier", ["Free", "Researcher"])
def test_plan_preview_matches_the_spec_example(tier):
    expected = load_json("plan_preview_example.synthetic.json")[tier]
    mine = preview(estimate_case(3, 5, 5), tier).to_dict()
    assert mine["hard_ceiling_credits"] == expected["hard_ceiling_credits"] and mine["monthly_credits"] == expected["monthly_credits"]
    assert mine["denied_if_run_now"] == expected["denied_if_run_now"]
    assert mine["share_of_monthly_allowance_at_ceiling"] == expected["share_of_monthly_allowance_at_ceiling"]
    assert mine["stages"] == expected["stages"]


def test_preview_refuses_an_unknown_tier():
    with pytest.raises(ValueError):
        preview(estimate_case(1, 1, 1), "Platinum")


def test_dispatch_refuses_past_the_ceiling_and_the_kill_switch_and_the_cap():
    assert dispatch_check("s", 5, ceiling=10, reserved_so_far=5).allowed
    over = dispatch_check("s", 6, ceiling=10, reserved_so_far=5)
    assert (over.allowed, over.code) == (False, "insufficient_credits")
    kill = KillSwitch()
    kill.engage("s", "synthetic reason")
    assert dispatch_check("s", 1, ceiling=10, reserved_so_far=0, kill=kill).code == "kill_switch_engaged"
    kill.release("s")
    kill.engage("*", "all stopped")
    assert dispatch_check("t", 1, ceiling=10, reserved_so_far=0, kill=kill).allowed is False
    with pytest.raises(ValueError):
        dispatch_check("s", -1, ceiling=10, reserved_so_far=0)


def test_member_cap_default_is_none_and_another_value_changes_the_outcome():
    """DEFAULT_ASSUMED F6-07: no member cap by default; with a cap the same dispatch is refused."""
    assert dispatch_check("s", 5, ceiling=100, reserved_so_far=0, member_used=900).allowed
    capped = dispatch_check("s", 5, ceiling=100, reserved_so_far=0, member_used=900, settings=Settings(member_cap_credits=900))
    assert (capped.allowed, capped.code) == (False, "member_cap_reached")


# ---------------------------------------------------------------- F6-09 profiles


def test_profile_versions_are_append_only_and_hashed():
    store = ProfileStore(known_stages=["a", "b"])
    one = store.save(AnalysisProfile("synthetic-default", ("a", "b"), {"n_perm": 100}, 50))
    same = store.save(AnalysisProfile("synthetic-default", ("a", "b"), {"n_perm": 100}, 50))
    two = store.save(AnalysisProfile("synthetic-default", ("a", "b"), {"n_perm": 200}, 50))
    assert same is one and two.version == 2 and one.profile_hash != two.profile_hash and store.versions("synthetic-default") == [1, 2]
    assert store.get("synthetic-default", 1) is one and store.get("synthetic-default") is two
    assert request_fields(two) == {"profile_hash": two.profile_hash, "stages": ["a", "b"], "ceiling_credits": 50}


PROFILE_CASES = {
    "PROFILE_NAME_INVALID": AnalysisProfile("bad name!", ("a",)),
    "PROFILE_STAGES_INVALID": AnalysisProfile("p", ("a", "a")),
    "PROFILE_STAGE_UNKNOWN": AnalysisProfile("p", ("zzz",)),
    "PROFILE_FIELD_FORBIDDEN": AnalysisProfile("p", ("a",), {"user_id": "x"}),
    "PROFILE_VALUE_FORBIDDEN": AnalysisProfile("p", ("a",), {"note": "1-100-A-T"}),
    "PROFILE_CEILING_INVALID": AnalysisProfile("p", ("a",), {}, 0),
}


@pytest.mark.parametrize("code", sorted(PROFILE_CASES))
def test_profile_code_has_a_failing_input(code):
    assert code in {i.code for i in profile_issues(PROFILE_CASES[code], ["a", "b"])}
    with pytest.raises(ProfileRefused):
        ProfileStore(["a", "b"]).save(PROFILE_CASES[code])


def test_every_profile_code_has_a_negative_case():
    assert set(PROFILE_CODES) == set(PROFILE_CASES)


# ---------------------------------------------------------------- F6-01 claims, edges, retry


def test_fifty_threads_claim_twenty_rows_and_every_row_is_claimed_once():
    clock = FakeClock()
    table = ClaimTable(clock)
    for i in range(20):
        table.add("run_a", f"stage_{i}", timeout_s=30, root_seed=1)
    got, lock = [], threading.Lock()

    def worker(n):
        while True:
            claims = table.claim(f"w{n}", limit=1)
            if not claims:
                return
            with lock:
                got.extend(claims)

    threads = [threading.Thread(target=worker, args=(n,)) for n in range(50)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(c.row_id for c in got) == list(range(20)) and {c.attempt for c in got} == {1} and len({c.token for c in got}) >= 1
    assert table.invariants() == []


def test_killed_worker_lease_expires_and_the_row_runs_again_with_the_same_seed():
    clock = FakeClock()
    table = ClaimTable(clock)
    row = table.add("run_a", "stage_a", timeout_s=30, root_seed=1)
    first = table.claim("w1")[0]
    clock.advance(30 + 59)
    assert table.reap() == []  # the lease is the timeout plus 60 seconds
    clock.advance(2)
    assert table.reap() == [(row, "ready_again")]
    second = table.claim("w2")[0]
    assert (second.attempt, second.seed, second.attempt_group) == (2, first.seed, first.attempt_group) and second.token > first.token
    with pytest.raises(LeaseLost):
        table.heartbeat(first.row_id, first.token)
    with pytest.raises(LeaseLost):
        table.complete(first.row_id, first.token, StageStatus.SUCCEEDED)
    done = table.complete(second.row_id, second.token, StageStatus.SUCCEEDED, credits_used=2)
    assert done.status is StageStatus.SUCCEEDED and done.credits_settled == 2 and table.invariants() == []
    with pytest.raises(AlreadyTerminal):
        table.complete(second.row_id, second.token, StageStatus.SUCCEEDED)


def test_after_the_last_attempt_an_expired_lease_is_failed_infrastructure():
    clock = FakeClock()
    table = ClaimTable(clock)
    table.add("run_a", "stage_a", timeout_s=10, root_seed=1, max_attempts=2)
    for _ in range(2):
        table.claim("w")
        clock.advance(10 + 61)
        action = table.reap()
    assert action[0][1] == "failed_infrastructure"
    row = table.rows()[0]
    assert row.status is StageStatus.FAILED and row.failure == "infrastructure" and row.credits_settled == 0


def test_heartbeat_extends_the_lease():
    clock = FakeClock()
    table = ClaimTable(clock)
    table.add("r", "s", timeout_s=10, root_seed=1)
    claim = table.claim("w")[0]
    clock.advance(60)
    until = table.heartbeat(claim.row_id, claim.token)
    clock.advance(60)
    assert table.reap() == [] and until > claim.lease_until


def test_cancel_moves_ready_rows_and_lets_a_running_row_finish():
    clock = FakeClock()
    table = ClaimTable(clock)
    for name in ("a", "b", "c"):
        table.add("run_a", name, timeout_s=10, root_seed=1)
    table.add("run_b", "other", timeout_s=10, root_seed=1)
    running = table.claim("w")[0]
    counts = table.cancel("run_a")
    assert counts == {"cancelled": 2, "cancelling": 1, "kept": 0}
    table.complete(running.row_id, running.token, StageStatus.SUCCEEDED, credits_used=1)  # the finished result is kept
    assert [r.status.value for r in table.rows()] == ["SUCCEEDED", "CANCELLED", "CANCELLED", "READY"] and table.invariants() == []


def test_cancelling_row_whose_worker_stopped_becomes_cancelled():
    table = ClaimTable(FakeClock())
    table.add("r", "s", timeout_s=10, root_seed=1)
    claim = table.claim("w")[0]
    table.cancel("r")
    table.finish_cancel(claim.row_id)
    assert table.rows()[0].status is StageStatus.CANCELLED and table.invariants() == []
    with pytest.raises(ValueError):
        table.complete(claim.row_id, claim.token, StageStatus.RUNNING)


def test_wes_csv_agrees_with_the_schema_table():
    """The spec's WES-to-platform table, read from the fixture, against `genoarch_schema.WES_STATE_TABLE` (the two were never compared before)."""
    lines = (FIXTURES / "wes_to_platform_states.synthetic.csv").read_text(encoding="utf-8").splitlines()
    assert lines[0] == "SYNTHETIC, not a real person"
    rows = list(csv.DictReader(lines[1:]))
    assert len(rows) == 15
    wes_rows = [r for r in rows if not r["source_state"].startswith("(no WES")]
    assert len(wes_rows) == len(WES_STATE_TABLE) == 11
    for row in wes_rows:
        mapped = WES_STATE_TABLE[WesState(row["source_state"])]
        assert mapped.platform_status == row["platform_stage_status"], row["source_state"]
        assert (mapped.failure_class.value if mapped.failure_class else "") == row["failure_class"], row["source_state"]
        assert (mapped.retry_rule, mapped.charge_rule, mapped.note) == (row["retry_rule"], row["charge_rule"], row["note"]), row["source_state"]


def test_wes_states_map_to_platform_statuses():
    """`genoarch_schema` and `genoarch_dag` each define a StageStatus enum; the values agree, so the comparison is by value (an interface note in the
    report)."""
    assert map_wes_state("QUEUED").status.value == StageStatus.READY.value and map_wes_state("CANCELING").status.value == StageStatus.CANCELLING.value
    assert map_wes_state("COMPLETE").status.value == "SUCCEEDED"
    assert map_wes_state("COMPLETE", abstention_present=True).status.value == "ABSTAINED"
    assert map_wes_state("CANCELED").status.value == "CANCELLED"
    assert {s.value for s in StageStatus} >= {"READY", "RUNNING", "CANCELLING", "CANCELLED", "ABSTAINED", "DENIED", "FAILED", "SKIPPED", "BLOCKED", "SUCCEEDED"}


@pytest.mark.parametrize("rule", [None, *ON_UPSTREAM])
@pytest.mark.parametrize("upstream", ["SUCCEEDED", "ABSTAINED", "SKIPPED", "FAILED", "DENIED", "BLOCKED", "CANCELLED"])
def test_edge_rule_table(rule, upstream):
    decision = resolve_edge(rule, upstream)
    effective = rule or "skip"
    if upstream == "SUCCEEDED":
        assert decision.action == "run"
    elif upstream in ("FAILED", "DENIED", "BLOCKED"):
        assert decision.action == "block" and decision.stage_status == "BLOCKED"
    elif upstream == "CANCELLED":
        assert decision.action == "skip"
    else:
        assert decision.action == {"skip": "skip", "carry_forward": "run_with_marker", "stop": "stop_run"}[effective]


def test_edge_rule_errors():
    with pytest.raises(ValueError):
        resolve_edge("maybe", "ABSTAINED")
    with pytest.raises(ValueError):
        resolve_edge("skip", "RUNNING")


def test_manual_retry_rules():
    failed = plan_retry("FAILED", "g1", 1, root_seed=7, run_id="r", stage="s")
    again = plan_retry("FAILED", "g1", 2, root_seed=7, run_id="r", stage="s")
    assert (failed.attempt_group, failed.new_group, failed.next_attempt) == ("g1", False, 2) and again.seed == failed.seed
    with pytest.raises(RetryRefused) as err:
        plan_retry("ABSTAINED", "g1", 1, root_seed=7, run_id="r", stage="s")
    assert err.value.code == "RETRY_RESOLVES_WITH_UNCHANGED"
    fresh = plan_retry("DENIED", "g1", 1, root_seed=7, run_id="r", stage="s", resolves_with_changed=True)
    assert (fresh.attempt_group, fresh.new_group, fresh.next_attempt) == ("g2", True, 1) and fresh.seed != failed.seed
    with pytest.raises(RetryRefused):
        plan_retry("SUCCEEDED", "g1", 1, root_seed=7, run_id="r", stage="s")
    with pytest.raises(ValueError):
        next_attempt_group("retry-1")


@pytest.mark.parametrize(
    "status,left,expected_status,failure,retry,charge",
    [
        (200, 0, "SUCCEEDED", None, False, 0),
        (429, 2, "RUNNING", "infrastructure", True, 0),
        (503, 0, "FAILED", "infrastructure", False, 0),
        (429, 0, "FAILED", "infrastructure", False, 0),
        (500, 1, "RUNNING", "infrastructure", True, 0),
        (404, 3, "FAILED", "stage_error", False, 0),
    ],
)
def test_upstream_errors_are_never_abstentions(status, left, expected_status, failure, retry, charge):
    out = classify_upstream(status, attempts_left=left)
    assert (out.status, out.failure_class, out.retry, out.charge) == (expected_status, failure, retry, charge)
    assert out.status != "ABSTAINED"


# ---------------------------------------------------------------- F6-10 determinism


def test_seeds_are_stable_per_stage_and_change_with_the_attempt_group():
    a = derive_seeds(7, "r", ["s1", "s2"])
    assert a == derive_seeds(7, "r", ["s1", "s2"]) and a["s1"] != a["s2"] and derive_seeds(7, "r", ["s1"], "g2")["s1"] != a["s1"]


def test_compare_outputs_per_class():
    exact, tol, stored = DeterminismSpec("exact"), DeterminismSpec("tolerance", rel=1e-6), DeterminismSpec("replay_stored_output")
    assert compare_outputs({"x": 1.0}, {"x": 1.0}, exact)["verdict"] == "identical"
    assert compare_outputs({"x": 1.0}, {"x": 1.0000001}, exact)["verdict"] == "mismatch"
    assert compare_outputs({"x": 1.0}, {"x": 1.0000001}, tol)["verdict"] == "within_tolerance"
    assert compare_outputs({"x": 1.0}, {"x": 1.1}, tol)["verdict"] == "mismatch"
    assert compare_outputs({"x": 1}, {"x": 2}, tol)["verdict"] == "mismatch"  # integers must match exactly
    assert compare_outputs("a", "b", stored)["verdict"] == "stored_output_reread"
    with pytest.raises(ValueError):
        DeterminismSpec("sometimes")
    with pytest.raises(ValueError):
        DeterminismSpec("tolerance", rel=-1)


def test_probe_catches_a_stage_that_ignores_its_declaration():
    import random

    def seeded(seed):
        return {"x": random.Random(seed).random()}

    ok = probe(seeded, 5, DeterminismSpec("exact"))
    assert ok.keeps_declaration and ok.seed_sensitive is True and ok.runs == 3
    counter = iter(range(100))
    broken = probe(lambda seed: next(counter), 5, DeterminismSpec("exact"))
    assert broken.keeps_declaration is False
    stored = probe(lambda seed: 1 / 0, 5, DeterminismSpec("replay_stored_output"))
    assert stored.runs == 0 and stored.verdicts == ("stored_output_reread",)


# ---------------------------------------------------------------- F6-11 replay policy and execution


@pytest.mark.parametrize(
    "tier,own,age,asof,expected_action,code",
    [
        ("Free", True, 5, None, "replay", None),
        ("Free", True, 5, "2024-01-01", "denied", "ASOF_SELECTION_PAID"),
        ("Free", False, 5, None, "denied", "REPLAY_NOT_OWN_RUN"),
        ("Free", True, 31, None, "denied", "REPLAY_RETENTION_EXPIRED"),
        ("Researcher", False, 400, None, "replay", None),
        ("Lab", True, 5, "2024-01-01", "new_run", None),
        ("Gold", True, 5, None, "denied", "TIER_UNKNOWN"),
    ],
)
def test_replay_policy_table(tier, own, age, asof, expected_action, code):
    decision = replay_policy(tier, own_run=own, run_age_days=age, requested_asof=asof, record_asof="2025-01-01")
    assert (decision.action, decision.code) == (expected_action, code)


def test_free_replay_setting_changes_the_outcome():
    """DEFAULT_ASSUMED D-SF6-6 b versus option a: Free does not replay at all."""
    assert replay_policy("Free", own_run=True, run_age_days=1, requested_asof=None, record_asof=None).allowed
    off = replay_policy("Free", own_run=True, run_age_days=1, requested_asof=None, record_asof=None, settings=Settings(free_replay_own_runs=False))
    assert (off.allowed, off.code) == (False, "REPLAY_NOT_ON_FREE")
    longer = replay_policy("Free", own_run=True, run_age_days=31, requested_asof=None, record_asof=None, settings=Settings(free_retention_days=60))
    assert longer.allowed


def test_execute_replay_calls_the_replay_only_when_everything_allows():
    registry = registry_of(resource_dict("r.one"), resource_dict("r.gone", retirement={"state": "unreachable", "bytes_available": False}))
    resolution = resolve(registry, request_of("2024-06-01", "r.one", "r.gone"))
    calls = []

    def replay_fn():
        calls.append(1)
        return {"match": ["a"]}

    holdings = MemoryHoldings()
    kwargs = dict(
        pins=resolution.pins,
        registry=registry,
        holdings=holdings,
        own_run=True,
        run_age_days=1,
        record_asof="2024-06-01",
        requested_asof=None,
        replay_fn=replay_fn,
    )
    impossible = execute_replay(tier="Researcher", **kwargs)
    assert impossible.status == "replay_impossible" and impossible.code == "REPLAY_IMPOSSIBLE" and calls == [] and impossible.notices
    denied = execute_replay(tier="Free", **{**kwargs, "requested_asof": "2023-01-01"})
    assert denied.status == "denied" and calls == []
    new_run = execute_replay(tier="Lab", **{**kwargs, "requested_asof": "2023-01-01"})
    assert new_run.status == "new_run" and calls == []
    ok_registry = registry_of(resource_dict("r.one"))
    ok_pins = resolve(ok_registry, request_of("2024-06-01", "r.one")).pins
    ok = execute_replay(tier="Researcher", **{**kwargs, "pins": ok_pins, "registry": ok_registry})
    assert ok.status == "replayed" and calls == [1] and ok.report == {"match": ["a"]} and ok.to_dict()["status"] == "replayed"


# ---------------------------------------------------------------- the worked example as a whole


def test_worked_example_runtime_section_holds_the_headline_numbers():
    result = run()["runtime"]
    assert result["cache"]["upstream_calls"] == 1 and result["claims"]["invariants"] == [] and result["claims"]["same_seed_on_second_attempt"] is True
