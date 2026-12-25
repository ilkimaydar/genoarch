"""Attestation (SF1 task 6) and withdrawal (SF1 task 12): human session only, wording hash, expiry, widening needs a fresh attestation, notices stay drafts."""

from __future__ import annotations

from datetime import timedelta

import genoarch_gov as gov
import pytest
from genoarch_governance_ext import (
    DEFAULT_SETTINGS,
    PURGE_STORE_NAMES,
    SCOPES,
    WORDINGS,
    AuditChain,
    MemoryStore,
    Session,
    WithdrawalPlan,
    WithdrawalRefused,
    amend_record,
    counter_request_ids,
    execute_withdrawal,
    is_live,
    make_attestation,
    notices_for,
    plan_withdrawal,
    revoked_copy,
    wording_for,
    wording_hash,
)
from genoarch_schema.governance import Attestation

from tests._helpers import HUMAN, HUMAN_AAL1, NOW, SCRIPT, c1

KW = dict(attestation_id="att_synth00009", now=NOW, consent_basis="explicit_consent", jurisdiction="US", ethics_ref="SYNTH-EXEMPT-0002")


@pytest.mark.parametrize("scope", SCOPES)
def test_each_scope_builds_a_valid_stored_attestation(scope):
    outcome = make_attestation(HUMAN, scope, **KW)
    assert outcome.ok and outcome.code is None
    stored = Attestation.model_validate(outcome.attestation)
    assert stored.scope == scope and stored.session_kind == "interactive_human"
    assert stored.statement_sha256 == wording_hash(wording_for(scope))


@pytest.mark.parametrize(
    ("session", "code"),
    [
        (SCRIPT, "needs_human_session"),
        (Session("script", 2, "usr_synth00001"), "needs_human_session"),
        (Session("prefilled_form", 2, "usr_synth00001"), "needs_human_session"),
        (Session("service", 2, "usr_synth00001"), "needs_human_session"),
        (HUMAN_AAL1, "needs_mfa"),
    ],
)
def test_only_an_interactive_human_at_the_second_factor_attests(session, code):
    outcome = make_attestation(session, "intake", **KW)
    assert not outcome.ok and outcome.code == code and outcome.gov_code == "GOV_ATTESTATION_REQUIRED" and outcome.attestation is None


def test_unknown_scope_and_personal_looking_references_are_refused():
    assert make_attestation(HUMAN, "everything", **KW).code == "not_permitted"
    assert make_attestation(HUMAN, "intake", **{**KW, "ethics_ref": "someone" + "@" + "example.org"}).code == "not_permitted"


def test_a_different_wording_gives_a_different_hash():
    a = make_attestation(HUMAN, "intake", **KW).attestation["statement_sha256"]
    b = make_attestation(HUMAN, "intake", **KW, wording_text=wording_for("intake") + ".").attestation["statement_sha256"]
    assert a != b and wording_hash("x") == wording_hash("x")
    assert all(text.startswith("DRAFT WORDING FOR COUNSEL REVIEW (UNVERIFIED).") for text in WORDINGS.values())
    with pytest.raises(KeyError):
        wording_for("intake", 99)


def test_liveness_expiry_and_revocation():
    live = make_attestation(HUMAN, "intake", **KW, expires_at=NOW + timedelta(days=1)).attestation
    assert is_live(live, NOW) and not is_live(live, NOW + timedelta(days=2))
    gone = revoked_copy(live, NOW)
    assert gone["revoked_at"] and not is_live(gone, NOW) and live["revoked_at"] is None  # the original is untouched


def amend(session, mutate, **extra):
    return amend_record(c1(), mutate, session=session, now=NOW, attestation_id="att_synth00009", ethics_ref="SYNTH-EXEMPT-0002", jurisdiction="US", **extra)


def test_a_narrowing_needs_no_attestation_and_applies_at_once():
    outcome = amend(SCRIPT, lambda body: body.__setitem__("processors_allowed", ["gnomad"]))
    assert outcome.record and outcome.widened == () and not outcome.attestation_added and outcome.record["record_version"] == 2
    assert len(outcome.record["attestations"]) == len(c1()["attestations"])


def test_a_widening_by_a_human_adds_an_attestation_and_keeps_the_chain():
    outcome = amend(HUMAN, lambda body: body.__setitem__("processors_allowed", [*body["processors_allowed"], "uniprot"]))
    assert outcome.record and outcome.widened == ("processors_allowed",) and outcome.attestation_added
    assert outcome.record["attestations"][-1]["scope"] == "amendment_widen"
    assert outcome.record["audit"]["prev_hash"] == c1()["audit"]["entry_hash"] and gov.check_amendment(c1(), outcome.record, now=NOW).allowed


@pytest.mark.parametrize("session", [SCRIPT, HUMAN_AAL1])
def test_a_widening_by_a_script_or_a_weak_session_is_refused(session):
    outcome = amend(session, lambda body: body.__setitem__("processors_allowed", [*body["processors_allowed"], "uniprot"]))
    assert outcome.record is None and outcome.code == "GOV_ATTESTATION_REQUIRED"


def test_a_change_that_cannot_be_compared_or_sealed_is_refused_not_raised():
    assert amend(HUMAN, lambda body: body.__setitem__("data_class", "C9")).code == "GOV_NO_RECORD"
    assert amend(HUMAN, lambda body: body.__setitem__("jurisdiction", 12)).code == "GOV_NO_RECORD"
    assert amend_record({"not": "a record"}, lambda body: None, session=HUMAN, now=NOW, attestation_id="att_synth00009").code == "GOV_NO_RECORD"


def test_withdrawal_plan_revokes_attestations_and_schedules_deletion_within_the_backup_window():
    plan = plan_withdrawal(c1(), session=HUMAN, now=NOW, attestation_id="att_synth00009")
    assert isinstance(plan, WithdrawalPlan) and plan.record["status"] == "revoked" and plan.live_scopes == ("intake",)
    assert plan.deletion_due_by == (NOW + timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ") and plan.stores == PURGE_STORE_NAMES
    assert gov.check(plan.record, "persistence", {"where": "server", "ttl_days": 30}, now=NOW).code.value == "GOV_NOT_ACTIVE"
    assert all(a["revoked_at"] for a in plan.record["attestations"])


@pytest.mark.parametrize(("session", "code"), [(SCRIPT, "needs_human_session"), (HUMAN_AAL1, "needs_mfa")])
def test_withdrawal_needs_a_person_at_the_second_factor(session, code):
    refused = plan_withdrawal(c1(), session=session, now=NOW, attestation_id="att_synth00009")
    assert isinstance(refused, WithdrawalRefused) and refused.code == code


def test_a_second_withdrawal_is_refused():
    plan = plan_withdrawal(c1(), session=HUMAN, now=NOW, attestation_id="att_synth00009")
    again = plan_withdrawal(plan.record, session=HUMAN, now=NOW, attestation_id="att_synth00010")
    assert isinstance(again, WithdrawalRefused) and again.code == "GOV_NOT_ACTIVE"


def test_notices_are_labelled_automated_and_not_sent():
    notices = notices_for("2027-01-01T08:00:00Z")
    assert notices and all(n.status == "DRAFT_NOT_SENT" and n.automated and n.text.startswith("AUTOMATED NOTICE.") for n in notices)
    assert any("2027-01-01T08:00:00Z" in n.text for n in notices)
    assert all("was not sent" in n.text for n in notices)


def test_execute_withdrawal_writes_revocation_rows_then_purges():
    plan = plan_withdrawal(c1(), session=HUMAN, now=NOW, attestation_id="att_synth00009")
    chain = AuditChain(lambda: NOW)
    stores = [MemoryStore(name, {"case_synth00002": 1}) for name in PURGE_STORE_NAMES]
    outcome = execute_withdrawal(plan, stores, now=NOW, audit=chain, request_ids=counter_request_ids(), receipt_id="rcpt_synth0001", actor_id=HUMAN.user_id)
    assert outcome.status == "purged" and outcome.receipt.row_counts["case_record"] == 1
    assert [r["action"] for r in chain.rows()] == ["consent.revoke", "case.purge"] and chain.verify() == []
    assert outcome.tombstone.reason_code == "withdrawn" and DEFAULT_SETTINGS.who_attests == "researcher_interactive_session"
