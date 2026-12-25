"""SB7-04: the gates in front of the deposit draft."""

from __future__ import annotations

import socket
from datetime import date, datetime, timezone

import pytest
from genoarch_routing.common import RoutingError, verify_hash
from genoarch_routing_ext import AttestationStore, ScopePolicy, TargetPolicy
from genoarch_routing_ext.common_ext import wording_findings
from genoarch_routing_ext.deposit_gates import GATE_ORDER, NoEgress, from_s17_signoff, gated_deposit, package_validity, sf3_check

from ._helpers import AT, NOW, ON, deposit_input, gov_projection, level2_record, public_record, s17_signoff, signoffs_for, write_attestation


def signoff_dicts(inp=None, **changes):
    inp = inp or deposit_input()
    given = [i for i in inp["items"] if i.get("signoff_id")]
    return [from_s17_signoff(s, i["gene_symbol"]) for s, i in zip(signoffs_for(inp["items"]), given)]


def run(**changes):
    store = AttestationStore()
    scope = changes.pop("attestation_scope", "repository_deposit")
    aid = write_attestation(store, scope=scope)
    kw = dict(
        on=ON,
        at=AT,
        attestation=store.get(aid),
        signoffs=signoff_dicts(),
        gov_record=level2_record(),
        now=NOW,
        gov_projection=gov_projection(),
    )
    kw.update(changes)
    return gated_deposit(deposit_input(), **kw)


def gate(out, name):
    return next(g for g in out["gates"] if g["gate"] == name)


def test_every_gate_passes_and_the_draft_is_built_with_no_connection_attempt():
    result = run()
    out = result["output"]
    assert out["status"] == "ANSWERED" and verify_hash(out) and result["refusal_event"] is None
    assert [g["gate"] for g in out["gates"]] == list(GATE_ORDER) and all(g["passed"] for g in out["gates"])
    assert out["egress_attempts"] == 0 and gate(out, "build")["egress_attempts"] == 0 and out["review_flag"] is False
    assert len(result["files"]) == 1 and out["package"]["held_back"] == [{"item": "SYNTHG3 3:g.3000400G>A", "reason": "signoff_missing"}]
    assert {n["decision_ids"][0] for n in out["default_assumed"]} == {"SB7-D1", "SB7-D2"}
    assert wording_findings(out) == []


def test_the_governance_gate_denies_a_record_without_a_level_two_attestation():
    result = run(gov_record=public_record())
    out = result["output"]
    assert out["status"] == "DENIED" and out["abstention"]["reason"] == "consent_missing" and gate(out, "governance")["passed"] is False
    assert out["package"] is None and result["files"] == {}
    assert result["refusal_event"] is not None and "sha256:" + result["refusal_event"]["output_hash"] == out["output_hash"]


def test_a_missing_or_wrong_scope_attestation_denies_before_the_governance_gate():
    out = run(attestation_scope="level2_phenotype_variant")["output"]
    assert out["status"] == "DENIED" and [g["gate"] for g in out["gates"]] == ["target", "attestation"]
    assert run(attestation=None)["output"]["status"] == "DENIED"


def test_an_expired_attestation_denies():
    store = AttestationStore()
    aid = write_attestation(store, expires=date(2026, 12, 22))
    assert run(attestation=store.get(aid))["output"]["status"] == "DENIED"


def test_the_privacy_gate_stops_the_build_and_the_sf3_code_passes_through():
    projection = {**gov_projection(), "egress_ceiling": "E2"}
    out = run(gov_projection=projection)["output"]
    assert out["status"] == "ABSTAINED" and out["abstention"]["reason"] == "PRIV_BLOCKED" and gate(out, "privacy")["passed"] is False
    assert out["package"] is None


def test_the_privacy_gate_needs_the_governance_projection():
    out = run(gov_projection=None)["output"]
    assert (
        out["status"] == "ABSTAINED"
        and out["abstention"]["reason"] == "privacy_input_missing"
        and out["abstention"]["resolves_with"] == "governance_projection"
    )


def test_sf3_is_called_with_the_export_payload_and_a_pseudonymous_case_id():
    verdict = sf3_check(deposit_input()["items"], gov_projection(), case_id="SYN-0001", as_of="2026-12-23")
    assert verdict == {"verdict": "pass", "label": "identifiable", "code": None}
    other = sf3_check(deposit_input()["items"], {**gov_projection(), "egress_ceiling": "E1"}, case_id="SYN-0001", as_of="2026-12-23")
    assert other["verdict"] == "abstain" and other["code"] == "PRIV_BLOCKED"


def test_the_target_gate_follows_the_setting():
    inp = {**deposit_input(), "target": "ega_metadata"}
    store = AttestationStore()
    att = store.get(write_attestation(store))
    base = dict(on=ON, at=AT, attestation=att, signoffs=signoff_dicts(), gov_record=level2_record(), now=NOW, gov_projection=gov_projection())
    skipped = gated_deposit(inp, **base)["output"]
    assert skipped["status"] == "SKIPPED" and skipped["package"] is None and gate(skipped, "target")["passed"] is False
    widened = gated_deposit(inp, targets=TargetPolicy("all_archives"), **base)["output"]
    assert widened["status"] == "SKIPPED" and widened["target_note"] != skipped["target_note"] and widened["output_hash"] != skipped["output_hash"]
    assert widened["default_assumed"][0]["choice"] == "all_archives" and "never a data file" in widened["target_note"]
    with pytest.raises(RoutingError):
        gated_deposit({**inp, "target": "not_a_target"}, **base)


def test_the_scope_setting_changes_which_attestation_and_which_sharing_level_is_needed():
    level2 = ScopePolicy("level2")
    assert run(attestation_scope="level2_phenotype_variant", scope=level2)["output"]["status"] == "ANSWERED"
    assert run(scope=level2)["output"]["status"] == "DENIED"  # an attestation of the default scope no longer counts
    level1 = ScopePolicy("level1")
    ok = run(attestation_scope="level1_terms", scope=level1, gov_record=public_record())["output"]
    assert ok["status"] == "ANSWERED" and gate(ok, "attestation")["required_scope"] == "level1_terms"
    assert ok["default_assumed"][1]["choice"].startswith("level1")


def test_an_item_with_a_withdrawn_signoff_is_held_back():
    inp = deposit_input()
    withdrawn = from_s17_signoff(s17_signoff("so_SYN_002", "12:g.2000300C>T", status="withdrawn"), "SYNTHG2")
    kept = from_s17_signoff(s17_signoff("so_SYN_001", "7:g.1000200G>A"), "SYNTHG1")
    out = run(signoffs=[kept, withdrawn])["output"]
    reasons = {h["item"].split()[0]: h["reason"] for h in out["package"]["held_back"]}
    assert reasons["SYNTHG2"] != "" and "SYNTHG1" not in reasons and inp["items"][1]["gene_symbol"] == "SYNTHG2"


def test_the_s17_signoff_class_is_copied_byte_for_byte():
    record = from_s17_signoff(s17_signoff("so_SYN_001", "7:g.1000200G>A", acmg_class="uncertain_significance"), "SYNTHG1")
    assert record["acmg_class"] == "uncertain_significance" and record["subject"] == "SYNTHG1 7:g.1000200G>A" and record["actor_type"] == "human_session"


def test_no_egress_makes_connections_fail_counts_them_and_restores_the_functions():
    original = socket.socket.connect
    with NoEgress() as guard:
        with pytest.raises(RoutingError):
            socket.create_connection(("127.0.0.1", 9))
        with pytest.raises(RoutingError):
            socket.getaddrinfo("localhost", 80)
        assert guard.attempts == 2
    assert socket.socket.connect is original


def test_the_review_flag_is_raised_for_many_attestations_by_one_account():
    store = AttestationStore()
    for hour in range(6, 11):
        write_attestation(store, hour=hour, expires=date(2027, 6, 30 - hour))
    assert run(attestation_rows=store.rows())["output"]["review_flag"] is True


def test_a_built_package_is_invalidated_when_its_attestation_expires_or_a_signoff_is_withdrawn():
    store = AttestationStore()
    aid = write_attestation(store, expires=date(2026, 12, 25))
    att = store.get(aid)
    built = run(attestation=att)
    package, signoffs = built["output"]["package"], signoff_dicts()
    released = [s["signoff_id"] for s in signoffs]
    fine = package_validity(package, attestation=att, signoffs=signoffs, released_signoff_ids=released, on=ON)
    assert fine["state"] == "valid" and not fine.get("download_blocked", False)
    late = package_validity(package, attestation=att, signoffs=signoffs, released_signoff_ids=released, on=date(2026, 12, 26))
    assert late == {"state": "invalidated", "reason": "attestation", "download_blocked": True}
    gone = [{**signoffs[0], "status": "withdrawn"}, signoffs[1]]
    after = package_validity(package, attestation=att, signoffs=gone, released_signoff_ids=released, on=ON)
    assert after["state"] == "invalidated" and after.get("download_blocked") is True
    store.revoke(
        __import__("genoarch_routing_ext").HumanSession("interactive_human", "usr_synth00001", "investigator"),
        aid,
        revoked_at=datetime(2026, 12, 24, tzinfo=timezone.utc),
    )
    assert package_validity(package, attestation=store.get(aid), signoffs=signoffs, released_signoff_ids=released, on=ON)["state"] == "invalidated"


@pytest.mark.parametrize("verdict", ["generalise", "abstain"])
def test_an_sf3_verdict_other_than_pass_stops_the_build_with_no_package(monkeypatch, verdict):
    """SB7 section 7: an SF3 verdict of generalise or abstain stops the build. Only `abstain` was exercised before this test."""
    from genoarch_routing_ext import deposit_gates

    stub = {"verdict": verdict, "label": "identifiable", "code": None}
    monkeypatch.setattr(deposit_gates, "sf3_check", lambda items, gov_projection, *, case_id, as_of: stub)
    out = run()["output"]
    assert out["status"] == "ABSTAINED" and out["package"] is None and gate(out, "privacy")["passed"] is False
    assert "(verdict " + verdict + ")" in out["abstention"]["detail"]
