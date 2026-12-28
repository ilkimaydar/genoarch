"""Amendments: which dimensions a new version widens, and the rule that a widening needs a fresh human attestation (SF1 section 4)."""

from __future__ import annotations

import copy

import genoarch_gov as gov
import pytest

from ._helpers import NOW, att, code_of, finalize, load_example, mutate, next_version

C1 = "cgr_c1_deidentified"


def old_record():
    return load_example(C1)


def amend(fn, *, fresh_at=None, old=None, created_at=None):
    return next_version(old or old_record(), fn, fresh_at=fresh_at, created_at=created_at)


def run(old, new, now=NOW):
    return gov.check_amendment(old, new, now=now)


# ---- which dimensions are widened ---------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "change,expected",
    [
        (lambda x: x.update(egress_ceiling="E3"), ["egress_ceiling"]),
        (lambda x: x.update(generative_model_use="local_only"), ["generative_model_use"]),
        (lambda x: x["retention"].update(**{"class": "R2"}), ["retention"]),
        (lambda x: x["retention"].update(purge_after_days=31), ["retention"]),
        (lambda x: x["platform_uses"].update(ancestry_stratification=True), ["platform_uses.ancestry_stratification"]),
        (lambda x: x["platform_uses"].update(reanalysis_watch=True), ["platform_uses.reanalysis_watch"]),
        (lambda x: x["platform_uses"].update(sharing_level=1), ["platform_uses.sharing_level"]),
        (lambda x: x.update(processors_allowed=x["processors_allowed"] + ["another_processor"]), ["processors_allowed"]),
        (lambda x: x.update(data_class="C0"), ["data_class_lowered"]),
        (lambda x: x["use_limits"]["duo"].pop(), ["use_limits_changed"]),
        (lambda x: x["use_limits"]["params"].update(regions=["US"]), ["use_limits_changed"]),
        (lambda x: x["licence"].update(class_c_evidence="included_by_researcher"), ["class_c_opt_in"]),
    ],
)
def test_each_widening_dimension_is_listed(change, expected):
    new = copy.deepcopy(old_record())
    change(new)
    assert gov.widened(old_record(), new) == expected


@pytest.mark.parametrize(
    "change",
    [
        lambda x: x.update(egress_ceiling="E1"),
        lambda x: x.update(egress_ceiling="E0"),
        lambda x: x["retention"].update(purge_after_days=10),
        lambda x: x["platform_uses"].update(drug_development_research=False),
        lambda x: x.update(processors_allowed=["gnomad"]),
        lambda x: x.update(processors_allowed=[]),
        lambda x: x.update(data_class="C3"),
        lambda x: x.update(status="suspended"),
        lambda x: x.update(created_at="2026-12-09T09:00:00Z"),
    ],
)
def test_narrowing_and_unrelated_changes_are_not_widening(change):
    new = copy.deepcopy(old_record())
    change(new)
    assert gov.widened(old_record(), new) == []


def test_clearing_controlled_access_is_a_widening():
    old = load_example("cgr_controlled_access")
    new = copy.deepcopy(old)
    new["controlled_access"] = False
    assert gov.widened(old, new) == ["controlled_access_cleared"]


def test_several_dimensions_are_listed_in_a_fixed_order():
    new = copy.deepcopy(old_record())
    new["egress_ceiling"] = "E3"
    new["retention"]["purge_after_days"] = 31
    new["processors_allowed"].append("x_processor")
    new["platform_uses"]["sharing_level"] = 2
    assert gov.widened(old_record(), new) == ["egress_ceiling", "retention", "platform_uses.sharing_level", "processors_allowed"]


def test_widened_reads_record_objects_and_data_alike_and_a_record_does_not_widen_itself():
    record, _ = gov.load_record(old_record())
    assert gov.widened(record, old_record()) == [] and gov.widened(old_record(), record) == []


def test_widened_refuses_what_is_not_a_record():
    with pytest.raises(TypeError):
        gov.widened(old_record(), 5)  # type: ignore[arg-type]
    with pytest.raises((KeyError, TypeError)):
        gov.widened(old_record(), {"egress_ceiling": "E9"})


# ---- the amendment decision ---------------------------------------------------------------------------------------------------------------


def test_narrowing_takes_effect_without_an_attestation():
    new = amend(lambda x: x.update(egress_ceiling="E1", processors_allowed=[]))
    d = run(old_record(), new)
    assert d.verdict is gov.Verdict.ALLOW_WITH_CONDITIONS and d.conditions == ("narrowing_takes_effect_immediately",)
    assert d.governance_hash == new["audit"]["entry_hash"]


def test_a_widening_without_a_fresh_attestation_is_denied_and_names_the_dimensions():
    new = amend(lambda x: x["platform_uses"].update(ancestry_stratification=True))
    d = run(old_record(), new)
    assert code_of(d) == "GOV_ATTESTATION_REQUIRED" and "platform_uses.ancestry_stratification" in d.details


def test_a_widening_with_a_fresh_human_attestation_is_allowed_with_the_dimensions_as_a_condition():
    new = amend(
        lambda x: x["retention"].update(**{"class": "R2", "purge_after_days": 200, "determination_ref": "SYNTH-RETDET-0001"}), fresh_at="2026-12-20T09:00:00Z"
    )
    d = run(old_record(), new)
    assert d.conditions == ("widened:retention",) and d.allowed


@pytest.mark.parametrize(
    "when,expected",
    [
        ("2026-12-01T09:00:00Z", "GOV_ATTESTATION_REQUIRED"),  # exactly when the old version was created: not newer
        ("2026-12-01T09:00:01Z", "OK"),
        ("2026-12-23T12:00:00Z", "OK"),  # exactly now
        ("2026-12-23T12:00:01Z", "GOV_ATTESTATION_REQUIRED"),  # dated after now: does not count
        ("2026-11-30T09:00:00Z", "GOV_ATTESTATION_REQUIRED"),
    ],
)
def test_an_attestation_counts_only_when_it_is_newer_than_the_old_version_and_not_in_the_future(when, expected):
    new = amend(lambda x: x["platform_uses"].update(reanalysis_watch=True), fresh_at=when)
    assert code_of(run(old_record(), new)) == expected


@pytest.mark.parametrize(
    "tweak",
    [
        lambda a: a.update(revoked_at="2026-12-21T00:00:00Z"),
        lambda a: a.update(expires_at="2026-12-22T00:00:00Z"),
        lambda a: a.update(expires_at="2026-12-23T12:00:00Z"),
        lambda a: a.update(scope="level1_terms"),
        lambda a: a.update(scope="intake"),
    ],
)
def test_an_attestation_that_is_revoked_expired_or_of_another_scope_does_not_count(tweak):
    def change(x):
        x["platform_uses"].update(reanalysis_watch=True)

    new = amend(change, fresh_at="2026-12-20T09:00:00Z")
    tweak(new["attestations"][-1])
    finalize(new)
    assert code_of(run(old_record(), new)) == "GOV_ATTESTATION_REQUIRED"


def test_an_attestation_that_has_not_yet_expired_still_counts():
    new = amend(lambda x: x["platform_uses"].update(reanalysis_watch=True), fresh_at="2026-12-20T09:00:00Z")
    new["attestations"][-1]["expires_at"] = "2026-12-24T00:00:00Z"
    finalize(new)
    assert run(old_record(), new).allowed


def test_the_old_intake_attestation_does_not_cover_a_widening():
    new = amend(lambda x: x["platform_uses"].update(reanalysis_watch=True))
    assert any(a["scope"] == "intake" for a in new["attestations"]) and code_of(run(old_record(), new)) == "GOV_ATTESTATION_REQUIRED"


# ---- the chain link -----------------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "tweak",
    [
        lambda x: x.update(record_version=3),
        lambda x: x.update(record_version=1, audit=dict(x["audit"], prev_hash=None)),
        lambda x: x["audit"].update(prev_hash="1" * 64),
        lambda x: x.update(case_id="case_synth54321"),
        lambda x: x.update(governance_id="gov_synth54321"),
    ],
)
def test_a_new_version_that_does_not_follow_the_old_one_is_denied(tweak):
    new = amend(lambda x: x.update(egress_ceiling="E1"))
    tweak(new)
    finalize(new)
    assert code_of(run(old_record(), new)) in ("GOV_HASH_MISMATCH", "GOV_NO_RECORD")
    assert not run(old_record(), new).allowed


def test_a_chain_break_is_reported_as_a_hash_mismatch_when_the_record_itself_is_valid():
    new = amend(lambda x: x.update(egress_ceiling="E1"))
    new["audit"]["prev_hash"] = "2" * 64
    finalize(new)
    d = run(old_record(), new)
    assert code_of(d) == "GOV_HASH_MISMATCH" and "does not follow" in d.reason


@pytest.mark.parametrize("status", ["revoked", "closed"])
def test_a_revoked_or_closed_record_is_not_amended(status):
    old = mutate(old_record(), lambda x: x.update(status=status))
    new = next_version(old, lambda x: x.update(status="active"))
    assert code_of(run(old, new)) == "GOV_NOT_ACTIVE"


@pytest.mark.parametrize("status", ["draft", "suspended", "expired"])
def test_a_record_that_is_not_active_can_still_be_amended(status):
    old = mutate(old_record(), lambda x: x.update(status=status))
    new = next_version(old, lambda x: x.update(status="active"))
    assert run(old, new).allowed


# ---- records that do not load -----------------------------------------------------------------------------------------------------------------


def test_the_old_record_must_load():
    missing = run(None, amend(lambda x: None))
    assert code_of(missing) == "GOV_NO_RECORD" and missing.reason.startswith("old record:") and missing.details == ("old",)
    tampered = run(dict(old_record(), egress_ceiling="E0"), amend(lambda x: None))
    assert code_of(tampered) == "GOV_HASH_MISMATCH" and tampered.reason.startswith("old record:")


def test_the_new_record_must_load_when_nothing_is_widened():
    new = amend(lambda x: x.update(egress_ceiling="E1"))
    new["data_class"] = "C9"
    finalize(new)
    d = run(old_record(), new)
    assert code_of(d) == "GOV_NO_RECORD" and d.governance_hash is None


def test_a_tampered_new_record_is_denied_as_a_hash_mismatch():
    new = amend(lambda x: x.update(egress_ceiling="E1"))
    new["egress_ceiling"] = "E0"
    assert code_of(run(old_record(), new)) == "GOV_HASH_MISMATCH"


def test_a_widening_that_also_breaks_an_invariant_is_reported_as_the_missing_attestation_and_is_denied_either_way():
    wide = amend(lambda x: x.update(egress_ceiling="E3"))  # INV-07: a hosted C1 case is capped at E2
    d = run(old_record(), wide)
    assert code_of(d) == "GOV_ATTESTATION_REQUIRED" and "new_record_also_invalid" in d.details and "INV-07" in d.details
    attested = amend(lambda x: x.update(egress_ceiling="E3"), fresh_at="2026-12-20T09:00:00Z")
    d2 = run(old_record(), attested)
    assert d2.denied and code_of(d2) == "GOV_NO_RECORD" and "INV-07" in d2.details


@pytest.mark.parametrize("garbage", [None, 5, "x", [], {}, object(), {"egress_ceiling": "E9"}])
def test_garbage_in_either_place_is_a_denial_and_never_an_exception(garbage):
    assert not run(old_record(), garbage).allowed
    assert not run(garbage, amend(lambda x: None)).allowed


@pytest.mark.parametrize("now", [None, "2026-12-23", 12345])
def test_a_clock_that_is_not_timezone_aware_is_refused_but_no_clock_reads_the_system_clock(now):
    new = amend(lambda x: x.update(egress_ceiling="E1"))
    if now is None:
        assert gov.check_amendment(old_record(), new).allowed  # reads the system clock; a narrowing needs no attestation
    else:
        assert code_of(gov.check_amendment(old_record(), new, now=now)) == "GOV_UNKNOWN_ACTION"


def test_the_denial_carries_a_plain_message_and_says_that_only_a_person_in_a_session_can_resolve_it():
    d = run(old_record(), amend(lambda x: x["platform_uses"].update(reanalysis_watch=True)))
    assert d.message.startswith("This needs your attestation in this session.") and "reanalysis watch" in d.message
    assert d.resolves_with is not None and "interactive session" in d.resolves_with and "script or a key cannot attest" in d.resolves_with
    assert att(1)["session_kind"] == "interactive_human"  # the attestation shape the rule expects: a person's session


# ---- what the rule does not see (the README lists these; if one is ever detected, the README must change with it) -----------------------------


@pytest.mark.parametrize(
    "change",
    [
        lambda x: x["legal_basis"].update(valid_to="2029-12-31"),
        lambda x: x["legal_basis"]["consent_elements"].update(data_linkage="yes", recontact_for_matching="yes"),
        lambda x: x["licence"].update(licence_mode="byo"),
        lambda x: x["operator"].update(charged=True, operator_profile="commercial"),
        lambda x: x["contains"].update(free_text=True, images=True),
        lambda x: x.update(deployment_kind="institution_hosted"),
    ],
    ids=["ethics_window", "consent_elements", "licence_mode", "operator_status", "contains_flags", "deployment_kind"],
)
def test_changes_the_rule_does_not_detect_are_not_reported_as_widening(change):
    new = copy.deepcopy(old_record())
    change(new)
    assert gov.widened(old_record(), new) == []


def test_reinstating_a_suspended_record_is_not_reported_as_widening():
    suspended = mutate(old_record(), lambda x: x.update(status="suspended"))
    reinstated = next_version(suspended, lambda x: x.update(status="active"))
    assert gov.widened(suspended, reinstated) == [] and run(suspended, reinstated).allowed
