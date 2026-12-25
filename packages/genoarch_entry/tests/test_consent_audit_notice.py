"""F1c: audit rows are token-only, the audit chain fails closed, handlers are complete, the purge window, the expiry timer, and the content-free notice
(acceptance F1C-5)."""

from __future__ import annotations

import re

from genoarch_entry import AuditLog, ConsentCase, UnavailableSink, build_notice, expiry_event, registry, verify_rows
from genoarch_entry.audit import TOKEN
from genoarch_entry.consent import parse_time
from genoarch_entry.matrix import MATRIX
from genoarch_entry.texts import KIND_LABELS

from ._helpers import NOW, actor, event, fresh_case, scenario, stand_in_hits


def _withdrawn():
    case = fresh_case()
    case.apply(event("withdrawn"), actor("human_admin"), now=NOW)
    return case


def test_every_audit_row_uses_a_registered_action_and_registered_detail_keys():
    case = _withdrawn()
    reg = registry()
    assert all(r["action"] in reg and set(r["detail"]) <= reg[r["action"]][1] for r in case.audit.rows)


def test_a_withdrawal_writes_one_consent_event_and_one_consent_propagate_per_artefact():
    kinds = [r["action"] for r in _withdrawn().audit.rows]
    assert kinds.count("consent.event") == 1 and kinds.count("consent.propagate") == 10 and len(kinds) == 11 and kinds[0] == "consent.event"


def test_audit_rows_hold_tokens_only_and_the_chain_verifies():
    case = _withdrawn()
    for row in case.audit.rows:
        assert all(isinstance(v, str) and TOKEN.fullmatch(v) for v in row["detail"].values())
        assert row["case_id"] is None or TOKEN.fullmatch(row["case_id"])
    assert verify_rows(case.audit.rows) == []
    assert case.audit.rows[0]["detail"] == {"kind": "withdrawn", "version": "4"} and case.audit.rows[0]["object_id"] == "ce_synth01"


def test_an_audit_row_never_carries_the_content_of_a_case():
    text = repr(_withdrawn().audit.rows)
    assert "HP:" not in text and "HGNC" not in text and "@" not in text


def test_when_the_audit_chain_is_unavailable_the_event_is_not_applied_and_nothing_is_kept():
    sc = scenario()
    case = ConsentCase(sc["chain"], sc["artefacts"], audit=AuditLog(UnavailableSink()))
    result = case.apply(event("withdrawn"), actor("human_admin"), now=NOW)
    assert not result.ok and result.code == "audit_unavailable" and result.alerts == ("audit_unavailable",)
    assert case.head.record_version == 3 and case.head.status == "active" and case.receipts == [] and case.notices == []
    assert [a.to_dict() for a in case.artefacts] == sc["artefacts"]
    assert case.audit.rows == ()


def test_a_refused_actor_while_the_audit_chain_is_down_is_still_refused_and_the_alert_is_raised():
    sc = scenario()
    case = ConsentCase(sc["chain"], sc["artefacts"], audit=AuditLog(UnavailableSink()))
    result = case.apply(event("withdrawn"), actor("script"), now=NOW)
    assert result.code == "needs_human_session" and result.alerts == ("audit_unavailable",)


def test_an_artefact_kind_with_no_handler_is_blocked_with_an_alert_and_an_error_receipt_while_the_event_applies():
    sc = scenario()
    odd = [dict(a) for a in sc["artefacts"]] + [{"id": "art_mystery_01", "kind": "mystery_kind", "state": "live"}]
    case = ConsentCase(sc["chain"], odd)
    result = case.apply(event("withdrawn"), actor("human_admin"), now=NOW)
    assert result.ok and case.head.status == "revoked" and result.alerts == ("no_handler:mystery_kind",)
    mystery = [a for a in case.artefacts if a.id == "art_mystery_01"][0]
    assert mystery.state == "blocked"
    rc = [r for r in result.receipts if r.artefact_kind == "mystery_kind"][0]
    assert rc.action == "blocked" and rc.outcome == "error"
    assert [r for r in case.audit.rows if r["detail"].get("result") == "no_handler"][0]["outcome"] == "error"


def test_a_matrix_with_a_missing_cell_blocks_that_artefact_at_run_time():
    short = {k: dict(v) for k, v in MATRIX.items()}
    del short["withdrawn"]["signoff"]
    sc = scenario()
    case = ConsentCase(sc["chain"], sc["artefacts"], matrix=short)
    result = case.apply(event("withdrawn"), actor("human_admin"), now=NOW)
    assert result.ok and "no_handler:signoff" in result.alerts
    assert [a.state for a in case.artefacts if a.kind == "signoff"] == ["blocked"]


def test_a_purge_that_misses_its_window_gets_an_error_receipt_and_the_status_stays_revoked():
    case = _withdrawn()
    assert case.overdue_purges("2026-12-30T12:00:00Z") == []  # due at, not before
    late = "2026-12-31T00:00:00Z"
    assert sorted(case.overdue_purges(late)) == ["art_cache_01", "art_case_run_01", "art_relative_m3", "art_relative_m4", "art_signoff_01"]
    receipts = case.flag_overdue_purges(late)
    assert len(receipts) == 5 and all(r.outcome == "error" and r.action == "purged" and r.event_id == "ce_synth01" for r in receipts)
    assert case.head.status == "revoked" and verify_rows(case.audit.rows) == []
    assert [r for r in case.audit.rows if r["detail"].get("result") == "purge_overdue"][0]["outcome"] == "error"


def test_nothing_is_flagged_when_no_purge_is_overdue_or_none_is_queued():
    assert fresh_case().flag_overdue_purges("2030-01-01T00:00:00Z") == ()
    assert _withdrawn().flag_overdue_purges("2026-12-24T00:00:00Z") == ()


def test_the_expiry_timer_fires_only_after_the_ethics_window_and_only_once():
    case = fresh_case()
    assert case.run_expiry_timer("2026-12-23T12:00:00Z").code == "not_due" and case.head.status == "active"
    late = "2028-01-02T09:00:00Z"
    result = case.run_expiry_timer(late)
    assert result.ok and case.head.status == "expired" and case.head.record_version == 4
    assert case.audit.rows[0]["actor_type"] == "system"
    assert case.run_expiry_timer(late).code == "not_due" and case.head.record_version == 4


def test_the_expiry_event_id_is_derived_so_a_second_timer_run_is_a_replay():
    case = fresh_case()
    a = expiry_event(case.head, "2028-01-02T09:00:00Z")
    b = expiry_event(case.head, "2028-01-02T09:00:00Z")
    assert a is not None and a == b and a.kind == "expired" and a.event_id.startswith("ce_exp_") and len(a.event_id) <= 64
    assert expiry_event(case.head, "2027-12-31T23:59:59Z") is None  # the window ends on valid_to, a date
    assert expiry_event(case.head, "2028-01-01T00:00:00Z") is not None


def test_the_notice_carries_no_case_record_or_artefact_identifier():
    case = _withdrawn()
    note = case.notices[0]
    for needle in (scenario()["chain"][0]["case_id"], scenario()["chain"][0]["governance_id"], "art_", "synth", "relative_ref", "m3", "m4", "ce_"):
        assert needle not in note, needle
    assert re.fullmatch(r"[^@]*", note)


def test_the_notice_is_labelled_automated_and_names_counts_and_a_closed_kind_label():
    for key, actor_key, label in (
        ("withdrawn", "human_admin", "consent withdrawn"),
        ("scope_watch", "human_admin", "use limits narrowed"),
        ("recontact", "human_admin", "recontact preference changed"),
        ("expired", "system", "approval expired"),
        ("relative", "human_admin", "a relative's consent withdrawn"),
    ):
        case = fresh_case()
        result = case.apply(event(key), actor(actor_key), now=NOW)
        assert result.notice.startswith("Automated notice: a consent change (%s)" % label) and "2026-12-23" in result.notice
        assert not stand_in_hits(result.notice)
    assert set(KIND_LABELS) == {"withdrawn", "scope_changed", "recontact_changed", "expired", "relative_withdrawn"}


def test_the_notice_mentions_a_sent_export_only_when_one_was_marked():
    assert "cannot be recalled" not in build_notice("expired", "2026-12-23", 3, 0)
    assert "cannot be recalled" in build_notice("withdrawn", "2026-12-23", 3, 1)
    case = fresh_case()
    assert "cannot be recalled" not in case.apply(event("scope_watch"), actor("human_admin"), now=NOW).notice
    case = fresh_case()
    assert "1 export(s)" in case.apply(event("scope_sharing"), actor("human_admin"), now=NOW).notice


def test_the_time_is_injected_and_a_malformed_time_cannot_be_used():
    import pytest

    with pytest.raises(ValueError):
        parse_time("2026-12-23")
    with pytest.raises(ValueError):
        fresh_case().apply(event("withdrawn"), actor("human_admin"), now="yesterday")
