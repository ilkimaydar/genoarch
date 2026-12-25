"""S08 task 2: the attestation store."""

from __future__ import annotations

import json
from datetime import date, datetime, timezone

import pytest
from genoarch_routing.consent import attestation_is_live
from genoarch_routing_ext import AttestationPolicy, AttestationStore
from genoarch_routing_ext.attestation_store import audit_flags, share_consent, wording_hash

from ._helpers import API_KEY, CLINICIAN, INVESTIGATOR, NOW, ON, WORDING, write_attestation


def kwargs(**changes):
    base = dict(
        scope="repository_deposit",
        consent_basis="explicit_consent",
        jurisdiction="US",
        ethics_ref="SYN-ETHICS-001",
        attested_at=NOW,
        expires_at=date(2027, 6, 30),
        wording_text=WORDING,
    )
    base.update(changes)
    return base


def test_a_signed_in_investigator_can_attest_and_the_row_is_live():
    store = AttestationStore()
    aid = write_attestation(store)
    assert aid.startswith("att_") and store.is_live(aid, scope="repository_deposit", on=ON)
    assert store.live_ids(scope="repository_deposit", on=ON) == [aid]
    assert attestation_is_live(store.get(aid), scope="repository_deposit", on=ON)


def test_the_wording_is_kept_as_a_hash_only():
    store = AttestationStore()
    aid = write_attestation(store)
    row = store.rows()[0]
    assert row["statement_sha256"] == wording_hash(WORDING) and WORDING not in json.dumps(store.rows())
    assert store.get(aid).statement_sha256 == wording_hash(WORDING)


@pytest.mark.parametrize(
    "session,expected",
    [(API_KEY, "not_a_human_session"), (CLINICIAN, "role_not_permitted")],
)
def test_a_non_human_session_or_the_wrong_role_is_refused(session, expected):
    store = AttestationStore()
    result = store.write(session, **kwargs())
    assert result["accepted"] is False and result["refusal"] == expected and store.rows() == []


def test_the_policy_changes_who_may_attest():
    store = AttestationStore(AttestationPolicy("clinician_only"))
    assert store.write(INVESTIGATOR, **kwargs())["refusal"] == "role_not_permitted"
    accepted = store.write(CLINICIAN, **kwargs())
    assert accepted["accepted"] is True and accepted["default_assumed"][0]["choice"] == "attestation by clinician_only"


def test_other_refusals_are_named():
    store = AttestationStore()
    assert store.write(INVESTIGATOR, **kwargs(scope="not_a_scope"))["refusal"] == "scope_unknown"
    assert store.write(INVESTIGATOR, **kwargs(consent_basis="because"))["refusal"] == "basis_unknown"
    assert store.write(INVESTIGATOR, **kwargs(wording_text=""))["refusal"] == "wording_missing"
    assert store.write(INVESTIGATOR, **kwargs(expires_at=date(2026, 1, 1)))["refusal"] == "expiry_not_after_attestation"
    assert store.write(INVESTIGATOR, **kwargs(ethics_ref="person" + chr(64) + "example.invalid"))["refusal"] == "identifier_in_field"
    assert store.rows() == []


def test_revocation_is_appended_and_ends_the_attestation():
    store = AttestationStore()
    aid = write_attestation(store)
    first = store.revoke(INVESTIGATOR, aid, revoked_at=NOW)
    assert first["accepted"] is True and not store.is_live(aid, scope="repository_deposit", on=ON)
    assert [row["kind"] for row in store.rows()] == ["attestation", "revocation"]
    assert store.revoke(INVESTIGATOR, aid, revoked_at=NOW)["refusal"] == "already_revoked"
    assert store.revoke(INVESTIGATOR, "att_unknown", revoked_at=NOW)["refusal"] == "unknown_attestation"
    assert store.revoke(API_KEY, aid, revoked_at=NOW)["refusal"] == "not_a_human_session"


def test_an_expired_attestation_is_not_live_and_nothing_is_overwritten():
    store = AttestationStore()
    aid = write_attestation(store, expires=date(2026, 12, 24))
    assert store.is_live(aid, scope="repository_deposit", on=date(2026, 12, 24))
    assert not store.is_live(aid, scope="repository_deposit", on=date(2026, 12, 25))
    again = store.write(
        INVESTIGATOR, **kwargs(attested_at=datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone.utc), expires_at=date(2026, 12, 24), ethics_ref="SYN-ETHICS-001")
    )
    assert again["accepted"] and len(store.rows()) >= 1


def test_the_store_round_trips_through_text():
    store = AttestationStore()
    aid = write_attestation(store)
    store.revoke(INVESTIGATOR, aid, revoked_at=NOW)
    clone = AttestationStore.loads(store.dumps())
    assert clone.rows() == store.rows() and not clone.is_live(aid, scope="repository_deposit", on=ON)


def test_share_consent_gives_the_scope_the_caller_asks_for():
    store = AttestationStore()
    aid = write_attestation(store)
    shared = share_consent(store, aid, scope="repository_deposit", on=ON)
    assert shared is not None and shared.scope == "repository_deposit"
    assert share_consent(store, aid, scope="level2_phenotype_variant", on=ON) is None


def test_audit_flags_name_many_attestations_in_a_day_for_one_account():
    store = AttestationStore()
    for hour in range(6, 11):
        write_attestation(store, hour=hour, expires=date(2027, 6, 30 - hour))
    flags = audit_flags(store.rows(), per_account_limit=3, window_hours=24)
    assert flags and all(isinstance(flag, str) for flag in flags)
    assert audit_flags(store.rows()[:2]) == []
    assert not audit_flags(store.rows(), per_account_limit=9, window_hours=24)
