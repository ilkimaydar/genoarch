"""Retention timers (SF1 task 9, SF2 section 4.3) and the purge, receipt and tombstone (SF2 section 2)."""

from __future__ import annotations

from datetime import timedelta

import genoarch_gov as gov
import pytest
from genoarch_governance_ext import (
    BACKUP_WINDOW_DAYS,
    DEFAULT_SETTINGS,
    PURGE_STORE_NAMES,
    AuditChain,
    MemoryStore,
    PurgeState,
    RetentionRefused,
    RetentionRegistry,
    content_denied,
    counter_request_ids,
    effective_days,
    make_tombstone,
    purge_case,
    run_sweep,
    start_timer,
    sweep_plan,
)

from tests._helpers import NOW, c1, sealed


def test_effective_days_is_the_least_of_the_limits():
    assert effective_days(30, 30) == 30
    assert effective_days(365, 3650) == 365
    assert effective_days(365, 3650, tier_cap_days=30) == 30
    assert effective_days(100, 1000, retention_model="b") == 30


def test_timer_follows_the_gate_and_the_class():
    timer = start_timer(c1(), "real_case_30d", NOW)
    assert (timer.case_id, timer.effective_days, timer.sf1_class, timer.registry_class) == ("case_synth00002", 30, "R1", "real_case_30d")
    assert timer.expires_at == NOW + timedelta(days=30) and timer.backup_clear_by == timer.expires_at + timedelta(days=BACKUP_WINDOW_DAYS)
    assert timer.governance_hash == c1()["audit"]["entry_hash"] and not timer.legal_hold
    assert set(timer.as_row()) >= {"case_id", "governance_hash", "expires_at", "backup_clear_by", "effective_days"}


def test_a_disabled_class_refuses_the_timer():
    with pytest.raises(RetentionRefused) as error:
        start_timer(c1(), "real_case_1y", NOW)  # D-SF2-3 option C keeps the longer tiers dark
    assert error.value.code == "GOV_RETENTION"
    allowed = RetentionRegistry(DEFAULT_SETTINGS.with_changes(case_retention_model="B"))
    assert start_timer(c1(), "real_case_1y", NOW, registry=allowed).effective_days == 30  # the record's own 30 days still bound it


def test_a_record_that_asks_for_more_than_the_class_gets_the_class_days():
    body = c1()
    body["retention"] = {**body["retention"], "purge_after_days": 30}
    assert start_timer(sealed(body), "real_case_30d", NOW).effective_days == 30


def test_unknown_class_and_bad_inputs_are_refused():
    with pytest.raises(KeyError):
        start_timer(c1(), "real_case_9y", NOW)
    with pytest.raises(RetentionRefused):
        start_timer(c1(), "real_case_30d", NOW.replace(tzinfo=None))
    broken = c1()
    broken["status"] = "withdrawn"
    with pytest.raises(RetentionRefused):
        start_timer(broken, "real_case_30d", NOW)


def test_the_gate_decides_when_the_institution_profile_has_the_30_day_cap():
    profile = gov.DeploymentProfile(retention_model="b")
    assert start_timer(c1(), "real_case_30d", NOW, profile=profile).effective_days == 30


def test_sweep_plan_orders_due_held_and_waiting():
    timer = start_timer(c1(), "real_case_30d", NOW)
    held = start_timer(c1(), "real_case_30d", NOW, legal_hold=True)
    assert len(sweep_plan([timer], timer.expires_at - timedelta(seconds=1)).due) == 0
    plan = sweep_plan([timer, held], timer.expires_at)
    assert (len(plan.due), len(plan.held), plan.not_due) == (1, 1, 0)
    assert sweep_plan([], NOW).due == ()


def stores_for(case_id: str, rows: int = 2) -> list[MemoryStore]:
    return [MemoryStore(name, {case_id: rows, "case_other": 1}) for name in PURGE_STORE_NAMES]


def test_purge_empties_every_store_and_issues_a_receipt_and_tombstone():
    chain, stores = AuditChain(lambda: NOW), stores_for("case_synth00002")
    outcome = purge_case("case_synth00002", stores, now=NOW, audit=chain, request_id="req-1", receipt_id="rcpt_synth0001", governance_hash="a" * 64)
    assert outcome.status == "purged" and outcome.receipt and outcome.tombstone
    assert outcome.receipt.row_counts == {name: 2 for name in sorted(PURGE_STORE_NAMES)} and outcome.receipt.audit_seq == 1
    assert all(s.count_case("case_synth00002") == 0 and s.count_case("case_other") == 1 for s in stores)
    assert chain.rows()[0]["action"] == "case.purge" and chain.verify() == []
    ok, why = outcome.tombstone.replay_possible()
    assert ok is False and "impossible" in why
    assert (
        outcome.tombstone.tombstone_digest
        == make_tombstone("case_synth00002", "a" * 64, NOW, "rcpt_synth0001", "retention_expired", outcome.receipt.policy_version).tombstone_digest
    )


def test_a_failing_store_leaves_the_purge_pending_with_no_receipt_and_a_retry_finishes():
    chain, stores = AuditChain(lambda: NOW), stores_for("case_synth00002")
    stores[3].fail = True
    first = purge_case("case_synth00002", stores, now=NOW, audit=chain, request_id="req-1", receipt_id="rcpt_synth0001")
    assert first.status == "pending" and first.receipt is None and first.state.failed == ("prov_event",)
    assert content_denied(first) == "no_grant"
    stores[3].fail = False
    second = purge_case("case_synth00002", stores, now=NOW, audit=chain, request_id="req-2", receipt_id="rcpt_synth0001", state=first.state)
    assert second.status == "purged" and len(chain) == 1  # the retry does not write a second purge row
    assert second.receipt.row_counts["prov_event"] == 2 and content_denied(second) == "case_purged"


def test_no_audit_row_means_no_deletion():
    chain, stores = AuditChain(lambda: NOW), stores_for("case_synth00002")
    chain.available = False
    outcome = purge_case("case_synth00002", stores, now=NOW, audit=chain, request_id="req-1", receipt_id="rcpt_synth0001")
    assert (outcome.status, outcome.code) == ("refused", "audit_unavailable")
    assert all(s.count_case("case_synth00002") == 2 for s in stores)


@pytest.mark.parametrize(
    "change",
    [{"reason_code": "because"}, {"now": NOW.replace(tzinfo=None)}, {"state": PurgeState("case_other", "rcpt_synth0001")}],
)
def test_refused_inputs_do_nothing(change):
    stores = stores_for("case_synth00002")
    args = {"now": NOW, "audit": AuditChain(lambda: NOW), "request_id": "req-1", "receipt_id": "rcpt_synth0001"}
    outcome = purge_case("case_synth00002", stores, **{**args, **change})
    assert outcome.status == "refused" and all(s.count_case("case_synth00002") == 2 for s in stores)


def test_a_store_missing_from_the_purge_is_refused():
    stores = stores_for("case_synth00002")[:-1]
    outcome = purge_case("case_synth00002", stores, now=NOW, audit=AuditChain(lambda: NOW), request_id="req-1", receipt_id="rcpt_synth0001")
    assert outcome.status == "refused" and "mirrored_export" in outcome.reason


def test_content_denied_is_none_for_other_states():
    assert content_denied(None) is None
    refused = purge_case("case_synth00002", [], now=NOW, audit=AuditChain(lambda: NOW), request_id="req-1", receipt_id="rcpt_synth0001")
    assert content_denied(refused) is None


def test_run_sweep_purges_the_due_cases_and_writes_a_summary_row():
    timer = start_timer(c1(), "real_case_30d", NOW)
    chain = AuditChain(lambda: NOW)
    shared = stores_for("case_synth00002")
    outcomes = run_sweep(
        [timer], lambda _t: shared, now=timer.expires_at, audit=chain, request_ids=counter_request_ids(), receipt_ids=counter_request_ids("rcpt_synth")
    )
    assert [o.status for o in outcomes] == ["purged"]
    assert [r["action"] for r in chain.rows()] == ["case.purge", "retention.sweep"] and chain.verify() == []


def test_tombstone_refuses_an_unknown_reason():
    with pytest.raises(ValueError):
        make_tombstone("case_synth00002", None, NOW, "rcpt_synth0001", "whim", "p")
