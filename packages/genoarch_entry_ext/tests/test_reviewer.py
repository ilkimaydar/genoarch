"""SX2-11 / SX2-D4: the reviewer pass (grants, a daily quota, the donation hook)."""

import pytest
from genoarch_entry_ext import reviewer as R
from genoarch_entry_ext.registry import UnifiedAuditLog
from genoarch_replay import ReplayGate, ReplayRequest, seal_record
from genoarch_replay.synthetic import RefusingTransport, build_registry, run_synthetic

from ._data import AT

DAY = "2026-12-25"
ACCOUNT = "acct_rev_1"


def setup(limit=R.REVIEWER_REPLAYS_PER_DAY, input_class="synthetic"):
    run = run_synthetic()
    sealed = seal_record(run.record, input_class=input_class)
    gate = ReplayGate(build_registry(transport=RefusingTransport()), run.blobs)
    log = UnifiedAuditLog()
    rp = R.ReviewerPass(gate, log, limit=limit)
    rp.grant(R.Grant(ACCOUNT, sealed["seal"]["record_hash"], DAY))
    return run, sealed, rp, log


def go(rp, run, sealed, *, account=ACCOUNT, day=DAY, origin="synthetic"):
    request = ReplayRequest(sealed["seal"]["record_hash"], origin)
    return rp.replay(sealed, request, account=account, day=day, at=AT, case_inputs=run.case_inputs)


def test_default_is_five_a_day_and_the_sixth_replay_is_refused_by_the_quota():
    run, sealed, rp, _ = setup()
    assert R.REVIEWER_REPLAYS_PER_DAY == 5
    outs = [go(rp, run, sealed) for _ in range(6)]
    assert [o.started for o in outs] == [True] * 5 + [False]
    assert outs[5].result.refused.code == "REPLAY_QUOTA" and outs[5].used_today == 5
    assert outs[0].labels == ("DEFAULT_ASSUMED SX2-D4(b)",)


def test_another_limit_changes_the_output():
    run, sealed, rp, _ = setup(limit=2)
    assert [go(rp, run, sealed).started for _ in range(3)] == [True, True, False]


def test_a_replay_without_a_grant_is_refused_and_uses_none_of_the_quota():
    run, sealed, rp, log = setup()
    out = go(rp, run, sealed, account="acct_other")
    assert out.refused == R.NO_GRANT and out.result is None and out.used_today == 0
    early = go(rp, run, sealed, day="2026-12-24")
    assert early.refused == R.NO_GRANT
    assert [r["detail"]["code"] for r in log.rows] == ["no_grant", "no_grant"] and log.verify() == []


def test_a_case_derived_run_still_needs_a_substitute_input_and_uses_no_quota():
    run, sealed, rp, _ = setup(input_class="case_derived")
    out = go(rp, run, sealed, origin="synthetic")
    assert out.refused is None and out.result.refused.code == "REPLAY_CASE_UNAVAILABLE" and out.used_today == 0 and not out.started


def test_the_donation_hook_moves_nothing_and_writes_one_counted_row():
    _, _, rp, log = setup()
    out = rp.donate("acct_author_1", ACCOUNT, 10, at=AT)
    assert out["moved"] is False and out["code"] == R.DONATION_WAITS and out["audit_seq"] == 1
    assert [r["detail"]["code"] for r in log.rows] == ["donation_waits"] and log.rows[0]["outcome"] == "denied"
    for bad in (0, -1, True, 2.5):
        with pytest.raises(ValueError):
            rp.donate("acct_author_1", ACCOUNT, bad, at=AT)
    with pytest.raises(ValueError):
        rp.donate("bad token", ACCOUNT, 1, at=AT)


def test_a_malformed_grant_is_refused():
    run, sealed, rp, _ = setup()
    for bad in (
        R.Grant("bad token", sealed["seal"]["record_hash"], DAY),
        R.Grant(ACCOUNT, "abc", DAY),
        R.Grant(ACCOUNT, sealed["seal"]["record_hash"], "25-12-2026"),
    ):
        with pytest.raises(ValueError):
            rp.grant(bad)
