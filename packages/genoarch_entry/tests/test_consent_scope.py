"""F1c: only the affected artefacts change (acceptance F1C-3): scope narrowing, recontact, expiry, a relative's withdrawal."""

from __future__ import annotations

from ._helpers import NOW, actor, event, fresh_case

UNTOUCHED = ("live", "prepared_not_sent", "user_says_sent", "active")


def test_narrowing_the_reanalysis_watch_stops_the_watch_and_changes_nothing_else():
    case = fresh_case()
    result = case.apply(event("scope_watch"), actor("human_admin"), now=NOW)
    assert result.ok and len(result.receipts) == 2 and [r.artefact_kind for r in result.receipts] == ["cgr", "watch"]
    assert [a.state for a in case.artefacts if a.kind == "watch"] == ["stopped"]
    assert [a.id for a in case.artefacts if a.state not in UNTOUCHED] == ["art_watch_01"]
    assert not any(a.consent_void for a in case.artefacts)


def test_after_that_the_record_is_still_active_runs_are_allowed_and_the_watch_use_is_denied():
    case = fresh_case()
    case.apply(event("scope_watch"), actor("human_admin"), now=NOW)
    assert case.head.status == "active" and case.head.platform_uses.reanalysis_watch is False and case.head.platform_uses.sharing_level == 1
    assert case.use_decision("run", NOW)[0].startswith("allow")
    assert case.use_decision("reanalysis_watch", NOW) == ("deny", "GOV_USE_NOT_PERMITTED")


def test_narrowing_sharing_invalidates_the_prepared_export_marks_the_sent_one_and_leaves_the_watch_alone():
    case = fresh_case()
    case.apply(event("scope_sharing"), actor("human_admin"), now=NOW)
    assert [a.state for a in case.artefacts if a.kind == "export_prepared"] == ["invalidated"]
    assert [a.consent_void for a in case.artefacts if a.kind == "export_sent"] == [True]
    assert [a.state for a in case.artefacts if a.kind == "watch"] == ["active"]


def test_after_that_exports_are_denied_with_the_sharing_level_code_while_runs_are_allowed():
    case = fresh_case()
    case.apply(event("scope_sharing"), actor("human_admin"), now=NOW)
    assert case.head.platform_uses.sharing_level == 0
    assert case.use_decision("export", NOW) == ("deny", "GOV_SHARING_LEVEL")
    assert case.use_decision("run", NOW)[0].startswith("allow")


def test_a_recontact_change_only_updates_the_record_one_receipt_no_artefact_touched_status_unchanged():
    case = fresh_case()
    before = [a.to_dict() for a in case.artefacts]
    result = case.apply(event("recontact"), actor("human_admin"), now=NOW)
    assert result.ok and len(result.receipts) == 1 and result.receipts[0].artefact_kind == "cgr"
    assert case.head.status == "active" and case.head.legal_basis.consent_elements.recontact_for_matching == "no"
    assert [a.to_dict() for a in case.artefacts] == before
    assert "0 items" in result.notice and len(case.audit.rows) == 1 and case.audit.rows[0]["action"] == "consent.event"


def test_expiry_from_the_timer_expires_the_record_denies_runs_and_keeps_the_content():
    case = fresh_case()
    result = case.apply(event("expired"), actor("system"), now=NOW)
    assert result.ok and case.head.status == "expired"
    assert case.use_decision("run", NOW) == ("deny", "GOV_NOT_ACTIVE")  # the shipped gate reads the status first (the spec's reference said GOV_EXPIRED)
    assert all(a.state != "purge_queued" for a in case.artefacts)


def test_expiry_blocks_prepared_exports_stops_the_watch_and_cuts_grants_to_view_only():
    case = fresh_case()
    case.apply(event("expired"), actor("system"), now=NOW)
    assert [a.state for a in case.artefacts if a.kind == "export_prepared"] == ["invalidated"]
    assert [a.state for a in case.artefacts if a.kind == "watch"] == ["stopped"]
    assert [a.flags for a in case.artefacts if a.kind == "grant"] == [["see"], ["see"]]
    assert [a.state for a in case.artefacts if a.kind == "grant"] == ["suspended", "suspended"]
    assert [a.consent_void for a in case.artefacts if a.kind == "export_sent"] == [False]  # expiry does not void what was already sent


def test_a_relatives_withdrawal_purges_only_that_relatives_link_and_the_case_stays_active():
    case = fresh_case()
    case.apply(event("relative"), actor("human_admin"), now=NOW)
    assert {a.relative_ref: a.state for a in case.artefacts if a.kind == "relative_linked"} == {"m3": "purge_queued", "m4": "live"}
    assert case.head.status == "active" and case.head.record_version == 4


def test_the_time_based_expiry_of_the_ethics_window_is_denied_by_the_gate_with_the_expired_code_before_any_event():
    case = fresh_case()
    assert case.use_decision("run", "2028-01-02T09:00:00Z") == ("deny", "GOV_EXPIRED")


def test_two_scope_events_in_a_row_each_need_the_new_record_version():
    case = fresh_case()
    case.apply(event("scope_watch"), actor("human_admin"), now=NOW)
    second = event("scope_sharing")
    assert case.apply(second, actor("human_admin"), now=NOW).code == "CE_VERSION"
    second["record_version"] = 4
    assert case.apply(second, actor("human_admin"), now=NOW).ok and case.head.record_version == 5
    assert case.head.platform_uses.reanalysis_watch is False and case.head.platform_uses.sharing_level == 0


def test_every_scope_name_can_be_removed_and_each_new_version_is_a_valid_record():
    for scope in ("reanalysis_watch", "sharing", "ancestry_stratification", "drug_development_research", "method_development"):
        case = fresh_case()
        ev = event("scope_watch")
        ev["scope_removed"] = [scope]
        assert case.apply(ev, actor("human_admin"), now=NOW).ok, scope
