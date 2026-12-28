"""F1c: withdrawal state, receipts and the 7-day purge (acceptance F1C-1), and the sent export (acceptance F1C-2)."""

from __future__ import annotations

from datetime import timedelta

from genoarch_entry.consent import asof_replay, parse_time

from ._helpers import NOW, actor, event, fresh_case, scenario, stand_in_hits


def _withdrawn():
    case = fresh_case()
    result = case.apply(event("withdrawn"), actor("human_admin"), now=NOW)
    return case, result


def _by_id(case):
    return {a.id: a for a in case.artefacts}


def test_withdrawal_is_accepted_from_a_human_admin_session_at_aal2():
    case, result = _withdrawn()
    assert result.ok and result.code is None and not result.replayed and result.alerts == ()


def test_the_status_becomes_revoked_the_version_rises_by_one_and_every_old_version_is_kept():
    case, _ = _withdrawn()
    assert case.head.status == "revoked" and case.head.record_version == 4
    assert [v.record_version for v in case.versions] == [1, 2, 3, 4]
    assert [v.status for v in case.versions] == ["active", "active", "active", "revoked"]
    assert case.versions[3].audit.prev_hash == case.versions[2].audit.entry_hash  # the new version is linked into the record chain


def test_the_spec_worked_example_eleven_receipts_five_queued_for_deletion_by_the_thirtieth():
    case, result = _withdrawn()
    assert len(result.receipts) == 11 and len({r.artefact_ref for r in result.receipts}) == 11
    queued = [a for a in case.artefacts if a.state == "purge_queued"]
    assert len(queued) == 5 and {a.purge_due for a in queued} == {"2026-12-30T12:00:00Z"}
    assert sum(1 for a in case.artefacts if a.consent_void) == 1


def test_one_receipt_per_artefact_plus_one_for_the_record_each_naming_its_audit_row():
    case, result = _withdrawn()
    acted = [r for r in result.receipts if r.artefact_kind != "cgr"]
    assert len(acted) == len(scenario()["artefacts"]) == 10 and result.receipts[0].artefact_kind == "cgr"
    assert [r.audit_seq for r in result.receipts] == list(range(1, 12))
    assert all(r.event_id == "ce_synth01" and r.outcome == "done" for r in result.receipts)
    assert case.receipts == list(result.receipts)


def test_runs_caches_sign_offs_and_relative_links_are_queued_for_deletion_within_seven_days():
    case, _ = _withdrawn()
    effective = parse_time(event("withdrawn")["effective_at"])
    purged = [a for a in case.artefacts if a.kind in ("case_run", "derived_cache", "signoff", "relative_linked")]
    assert len(purged) == 5
    assert all(a.state == "purge_queued" and parse_time(a.purge_due) - effective <= timedelta(days=7) and a.purge_event_id == "ce_synth01" for a in purged)


def test_new_runs_and_exports_are_denied_by_the_shipped_gate_with_not_active():
    case, _ = _withdrawn()
    assert case.use_decision("run", NOW) == ("deny", "GOV_NOT_ACTIVE")
    assert case.use_decision("export", NOW) == ("deny", "GOV_NOT_ACTIVE")
    assert case.use_decision("reanalysis_watch", NOW) == ("deny", "GOV_NOT_ACTIVE")


def test_the_watch_is_stopped_both_grants_are_ended_and_the_prepared_export_is_invalidated():
    case, _ = _withdrawn()
    arts = _by_id(case)
    assert arts["art_watch_01"].state == "stopped" and arts["art_grant_01"].state == "ended" and arts["art_grant_02"].state == "ended"
    assert arts["art_export_prepared_01"].state == "invalidated"


def test_as_of_replay_is_impossible_after_withdrawal_and_possible_before():
    case, _ = _withdrawn()
    assert asof_replay(case.head) == "replay_impossible" and asof_replay(fresh_case().head) == "possible"


def test_the_old_record_version_is_untouched_for_the_tombstone():
    case, _ = _withdrawn()
    assert case.versions[2].status == "active" and case.versions[2].record_version == 3


def test_a_sent_export_is_marked_consent_void_with_a_notice_due_and_keeps_the_researchers_own_state():
    case, _ = _withdrawn()
    sent = _by_id(case)["art_export_sent_01"]
    assert sent.consent_void is True and sent.recipient_notice_due is True and sent.state == "user_says_sent" and sent.purge_due is None


def test_the_platform_never_writes_the_researchers_withdrawn_state_in_any_scenario():
    for key in ("withdrawn", "scope_watch", "scope_sharing", "recontact", "expired", "relative"):
        case = fresh_case()
        case.apply(event(key), actor("system" if key == "expired" else "human_admin"), now=NOW)
        assert all(a.state != "user_says_withdrawn" for a in case.artefacts), key


def test_the_notice_says_the_sent_export_cannot_be_recalled_and_leaves_the_withdrawal_record_to_the_researcher():
    case, result = _withdrawn()
    assert "cannot be recalled" in result.notice and "is for you to record" in result.notice and case.notices == [result.notice]
    assert result.notice.startswith("Automated notice:") and "10 items" in result.notice and "1 export(s)" in result.notice
    assert not stand_in_hits(result.notice)


def test_the_sent_export_receipt_reads_marked_not_purged():
    _, result = _withdrawn()
    assert [r.action for r in result.receipts if r.artefact_kind == "export_sent"] == ["marked"]


def test_after_a_withdrawal_the_record_hash_chain_still_verifies_from_the_stored_records():
    import genoarch_gov as gov
    from genoarch_gov.chain import GovernanceLog

    case, _ = _withdrawn()
    stored = [gov.record_data(v) for v in case.versions]
    assert len(GovernanceLog.from_records(stored).chain("gov_synth00002")) == 4
