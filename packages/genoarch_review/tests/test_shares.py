"""Read-only shares (backlog task 7; SL08 4.1; AT-8 and AT-9 in the parts that need no server): pinned, expiring, revocable, logged, evidence only."""

import json

import pytest
from genoarch_review import (
    CLASS_C_LABEL,
    AuditChain,
    NoteBook,
    ReviewPolicy,
    ScreenResult,
    ShareRegistry,
    VersionReview,
    VersionStore,
    verify_rows,
)
from genoarch_review.hashing import sha256_text
from genoarch_schema.governance import GovCode

from ._helpers import ANALYST, API, CASE, G1, HUMAN, OWNER, T0, dossier, gov_record, item, record_without_live_attestation, sealed_gov_example

NOW = "2026-12-11T09:30:00Z"
IN_30 = "2027-01-10T09:30:00Z"
CANARY = "CANARY-OTTER-" + "5512"


def build(*, items=None, profile="partner_share", registry=None):
    store = VersionStore()
    version = store.add(dossier(items, profile=profile))
    audit = AuditChain()
    return store, version, audit, registry or ShareRegistry(audit=audit)


def grant(registry, version, **kw):
    args = {
        "grant_id": "g1",
        "record": gov_record(),
        "version": version,
        "grantee": "acct_collab",
        "flags": ("see",),
        "actor": OWNER,
        "role": "owner",
        "session": HUMAN,
        "at": NOW,
        "expires_at": IN_30,
    }
    args.update(kw)
    return registry.grant(**args)


def test_a_named_grant_is_pinned_read_only_and_says_nothing_was_sent():
    store, version, audit, registry = build()
    out = grant(registry, version, flags=("see", "comment"))
    share = out.record
    assert out.ok and share.version_id == version.version_id and share.profile == "partner_share" and share.kind == "named" and share.token_hash is None
    assert share.flags == ("see", "comment") and share.gate_verdict in ("allow", "allow_with_conditions") and "Nothing was sent" in out.message
    assert [r["action"] for r in audit.rows] == ["share.grant"] and verify_rows(list(audit.rows)) == []


@pytest.mark.parametrize(
    "kwargs,code",
    [
        ({"role": "analyst"}, "ROLE_NOT_ALLOWED"),
        ({"role": "reviewer"}, "ROLE_NOT_ALLOWED"),
        ({"session": API}, "SESSION_NOT_INTERACTIVE"),
        ({"expires_at": NOW}, "EXPIRY_OUT_OF_RANGE"),
        ({"expires_at": "2026-12-01T00:00:00Z"}, "EXPIRY_OUT_OF_RANGE"),
        ({"expires_at": "2027-03-11T09:30:01Z"}, "EXPIRY_OUT_OF_RANGE"),
        ({"flags": ("comment",)}, "BAD_GRANT"),
        ({"flags": ("see", "see")}, "BAD_GRANT"),
        ({"flags": ("see", "run")}, "BAD_GRANT"),
        ({"sharing_level": 0}, "GATE_DENIED"),
        ({"sharing_level": 2}, "GATE_DENIED"),
    ],
)
def test_a_grant_that_breaks_a_rule_is_refused_with_a_code_and_nothing_is_stored(kwargs, code):
    store, version, audit, registry = build()
    out = grant(registry, version, **kwargs)
    assert not out.ok and out.code == code
    assert registry.grants_for(CASE) == () and len(audit) == 0


def test_ninety_days_is_the_longest_named_expiry():
    _, version, _, registry = build()
    assert grant(registry, version, expires_at="2027-03-11T09:30:00Z").ok


def test_only_a_partner_share_version_can_be_shared_and_the_record_must_be_the_cases_own():
    _, internal, _, registry = build(profile="internal")
    assert grant(registry, internal).code == "WRONG_PROFILE"
    _, version, _, registry = build()
    other = {**gov_record(), "case_id": "case_synth00099"}
    assert grant(registry, version, record=other).code == "CASE_MISMATCH"


def test_the_governance_gate_decides_the_sharing_level_the_attestation_and_controlled_access():
    _, version, _, registry = build()
    for name, why in (
        ("cgr_c1_deidentified.synthetic.json", GovCode.GOV_SHARING_LEVEL),
        ("cgr_controlled_access.synthetic.json", GovCode.GOV_CONTROLLED_ACCESS),
    ):
        out = grant(registry, version, record=sealed_gov_example(name))
        assert out.code == "GATE_DENIED" and out.message and out.record == why.value
    out = grant(registry, version, record=record_without_live_attestation())
    assert out.code == "GATE_DENIED" and out.record == GovCode.GOV_ATTESTATION_REQUIRED.value
    assert grant(registry, version, record=None).code == "CASE_MISMATCH"


def test_a_view_shows_evidence_only_with_a_watermark_the_notice_and_the_attribution_exactly():
    items = [
        item("gate", {"score": 0.384}, licence_class="B", attribution="SYNTHETIC attribution string"),
        item("expression", stage="S06", licence_class="C"),
        item("novelty", stage="S08", licence_class="D", link="https://example.invalid/synthetic/record/SYN-1"),
    ]
    store, version, audit, registry = build(items=items)
    grant(registry, version)
    out = registry.view("g1", presenter="acct_collab", at="2026-12-12T08:00:00Z", version=version, items=store.items(version.version_id))
    view = out.record
    assert (
        out.ok and view.watermark.startswith("acct_collab ") and version.content_sha256[:16] in view.watermark and view.notice.startswith("Research use only")
    )
    assert view.attributions == ("SYNTHETIC attribution string",) and view.expires_at == IN_30
    by_stage = {i["stage"]: i for i in view.items}
    assert by_stage["S05"]["value"] == {"score": 0.384}
    assert by_stage["S06"]["licence_label"] == CLASS_C_LABEL
    assert "value" not in by_stage["S08"] and by_stage["S08"]["link"].endswith("SYN-1") and "label" not in by_stage["S08"]
    assert registry.views("g1")[0].content_sha256 == version.content_sha256 and audit.rows[-1]["action"] == "share.view"


def test_every_refusal_of_a_view_is_coded_and_logs_nothing():
    store, version, audit, registry = build()
    grant(registry, version)
    items = store.items(version.version_id)
    base = {"at": "2026-12-12T08:00:00Z", "version": version, "items": items}
    assert registry.view("g1", presenter="acct_stranger", **base).code == "NOT_THE_GRANTEE"
    assert registry.view("missing", presenter="acct_collab", **base).code == "UNKNOWN_GRANT"
    assert registry.view("g1", presenter="acct_collab", **{**base, "at": "2026-12-10T08:00:00Z"}).code == "NOT_YET_VALID"
    assert registry.view("g1", presenter="acct_collab", **{**base, "at": IN_30}).code == "EXPIRED"
    assert registry.view("g1", presenter="acct_collab", **{**base, "items": items[:-1]}).code == "ITEMS_DO_NOT_MATCH_VERSION"
    assert registry.views() == () and [r["action"] for r in audit.rows] == ["share.grant"]


def test_expiry_is_checked_on_every_request():
    store, version, _, registry = build()
    grant(registry, version)
    base = {"presenter": "acct_collab", "version": version, "items": store.items(version.version_id)}
    assert registry.view("g1", at="2027-01-10T09:29:59Z", **base).ok
    assert registry.view("g1", at="2027-01-10T09:30:00Z", **base).code == "EXPIRED"
    assert registry.view("g1", at="2027-01-10T09:29:59Z", **base).ok  # an earlier time is still inside; the check is on the request time
    assert registry.is_active("g1", "2027-01-10T09:29:59Z") and not registry.is_active("g1", IN_30)


def test_revocation_holds_on_the_next_request_and_only_the_owner_can_revoke():
    store, version, audit, registry = build()
    grant(registry, version)
    base = {"presenter": "acct_collab", "at": "2026-12-12T08:00:00Z", "version": version, "items": store.items(version.version_id)}
    assert registry.view("g1", **base).ok
    assert registry.revoke("g1", actor=ANALYST, role="analyst", at=NOW).code == "ROLE_NOT_ALLOWED"
    assert registry.view("g1", **base).ok
    assert registry.revoke("g1", actor=OWNER, role="owner", at="2026-12-12T08:00:01Z").ok
    assert registry.view("g1", **base).code == "REVOKED" and not registry.is_active("g1", "2026-12-12T08:00:02Z")
    assert (
        registry.revoke("g1", actor=OWNER, role="owner", at=NOW).code == "ILLEGAL_TRANSITION"
        and registry.revoke("nope", actor=OWNER, role="owner", at=NOW).code == "UNKNOWN_GRANT"
    )
    assert [r["action"] for r in audit.rows] == ["share.grant", "share.view", "share.view", "share.revoke"]


def test_there_is_no_follow_latest_a_later_version_needs_a_new_grant():
    store, v1, _, registry = build()
    v2 = store.add(dossier([item("gate", {"n": 9})], run_id="run_2"), origin="reanalysis", parent_id=v1.version_id)
    grant(registry, v1)
    out = registry.view("g1", presenter="acct_collab", at="2026-12-12T08:00:00Z", version=v2, items=store.items(v2.version_id))
    assert out.code == "VERSION_NOT_PINNED"
    assert registry.view("g1", presenter="acct_collab", at="2026-12-12T08:00:00Z", version=v1, items=store.items(v1.version_id)).ok


def test_a_bearer_link_is_off_by_default_lasts_at_most_30_days_and_stores_only_a_token_hash():
    store, version, audit, registry = build()
    secret = "synthetic-link-" + "secret-value-0001"
    assert grant(registry, version, token=secret).code == "LINK_SHARING_OFF"
    link_registry = ShareRegistry(audit=audit, link_sharing=True)
    assert grant(link_registry, version, token=secret, expires_at="2027-01-12T09:30:00Z").code == "EXPIRY_OUT_OF_RANGE"
    out = grant(link_registry, version, token=secret)
    share = out.record
    assert out.ok and share.kind == "link" and share.token_hash == sha256_text(secret) and share.grantee.startswith("link:")
    stored = link_registry.stored_text + audit.to_jsonl() + share.model_dump_json()
    assert secret not in stored
    view = link_registry.view("g1", presenter=secret, at="2026-12-12T08:00:00Z", version=version, items=store.items(version.version_id))
    assert (
        view.ok
        and secret not in repr(view.record)
        and link_registry.view("g1", presenter="wrong", at="2026-12-12T08:00:00Z", version=version, items=store.items(version.version_id)).code
        == "NOT_THE_GRANTEE"
    )


def test_the_link_grant_cap_is_exactly_30_days():
    # VER15 boundary test: 30 days exactly is kept; one second more, and a 31st day, are refused (D-SL08-2, LINK_GRANT_MAX_DAYS).
    store, version, audit, registry = build()
    link_registry = ShareRegistry(audit=audit, link_sharing=True)
    secret = "synthetic-link-" + "secret-value-0002"
    assert grant(link_registry, version, token=secret, expires_at="2027-01-10T09:30:01Z").code == "EXPIRY_OUT_OF_RANGE"
    assert grant(link_registry, version, token=secret, expires_at="2027-01-11T09:30:00Z").code == "EXPIRY_OUT_OF_RANGE"
    assert grant(link_registry, version, token=secret, expires_at=IN_30).ok


def test_withdrawing_a_version_revokes_its_link_grants_but_not_a_named_grant():
    store, version, audit, _ = build()
    registry = ShareRegistry(audit=audit, link_sharing=True)
    grant(registry, version, grant_id="named")
    grant(registry, version, grant_id="link", token="synthetic-link-" + "secret-value-0002")
    review = VersionReview.open(version, ReviewPolicy(policy_id="policy_x"), [G1], actor=ANALYST, session=HUMAN, at=T0, request_id="req_o")
    assert review.withdraw(actor=OWNER, role="owner", session=HUMAN, at="2026-12-12T08:00:00Z", request_id="req_w", reason="case_closed", shares=registry).ok
    items = store.items(version.version_id)
    assert registry.view("link", presenter="synthetic-link-secret-value-0002", at="2026-12-12T09:00:00Z", version=version, items=items).code == "REVOKED"
    assert registry.view("named", presenter="acct_collab", at="2026-12-12T09:00:00Z", version=version, items=items).ok


def test_notes_and_decisions_never_appear_in_a_share_canary_check():
    """AT-8 in miniature: a canary typed into a note, a decision reason and a label appears in no share, audit row, grant or view log."""
    items = [item("gate", {"n": 1}, label="plain label")]
    store, version, audit, registry = build(items=items)
    book = NoteBook(screen=lambda t: ScreenResult(True, t, "OK"), audit=audit)
    assert book.add(
        note_id="n1",
        version=version,
        item_key=version.manifest[0].item_key,
        motivation="commenting",
        scope="case",
        author=ANALYST,
        role="analyst",
        at=T0,
        body=f"remark {CANARY}",
    ).ok
    review = VersionReview.open(
        version, ReviewPolicy(policy_id="policy_x", reject_needs_reason=False), [G1], actor=ANALYST, session=HUMAN, at=T0, request_id="req_o", audit=audit
    )
    review.record_decision(actor=ANALYST, role="analyst", session=HUMAN, at=T0, request_id="req_d", subject=G1, decision="retain")
    grant(registry, version)
    out = registry.view("g1", presenter="acct_collab", at="2026-12-12T08:00:00Z", version=version, items=store.items(version.version_id))
    haystack = " ".join([repr(out.record), registry.stored_text, audit.to_jsonl(), repr(registry.views()), out.message])
    assert CANARY not in haystack
    assert set(out.record.__dict__) == {"grant_id", "version_id", "content_sha256", "watermark", "notice", "items", "attributions", "expires_at"}
    assert json.dumps(out.record.items).count("remark") == 0


def test_a_share_view_is_deterministic():
    store, version, _, registry = build()
    grant(registry, version)
    args = {"presenter": "acct_collab", "at": "2026-12-12T08:00:00Z", "version": version, "items": store.items(version.version_id)}
    assert registry.view("g1", **args).record == registry.view("g1", **args).record
