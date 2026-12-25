"""F1c: the actor gate, event kind and record version, and replay (acceptance F1C-4)."""

from __future__ import annotations

import copy

import pytest
from genoarch_entry import ConsentCase, human_gate, parse_event
from genoarch_entry.consent import Actor, parse_actor
from genoarch_entry.texts import EXTRA_TEXTS, F1C_TEXTS

from ._helpers import NOW, actor, event, fresh_case, scenario, stand_in_hits


def _unchanged(case: ConsentCase) -> bool:
    return (
        case.head.record_version == 3
        and case.head.status == "active"
        and all(a.state in ("live", "prepared_not_sent", "user_says_sent", "active") for a in case.artefacts)
    )


def test_a_script_or_key_cannot_withdraw_it_needs_a_human_session_and_nothing_changes():
    case = fresh_case()
    result = case.apply(event("withdrawn"), actor("script"), now=NOW)
    assert not result.ok and result.code == "needs_human_session" and result.text == F1C_TEXTS["needs_human_session"]
    assert _unchanged(case)


def test_the_refusal_is_logged_once_as_an_auth_denied_row_and_no_consent_event_is_written():
    case = fresh_case()
    case.apply(event("withdrawn"), actor("script"), now=NOW)
    assert [r["action"] for r in case.audit.rows] == ["auth.denied"]
    assert (
        case.audit.rows[0]["detail"] == {"reason": "needs_human_session"}
        and case.audit.rows[0]["actor_type"] == "worker"
        and case.audit.rows[0]["outcome"] == "denied"
    )


def test_a_signed_in_human_without_the_admin_capability_gets_not_permitted():
    case = fresh_case()
    result = case.apply(event("withdrawn"), actor("human_viewer"), now=NOW)
    assert not result.ok and result.code == "not_permitted" and result.text == EXTRA_TEXTS["not_permitted"] and _unchanged(case)


def test_a_human_session_below_aal2_gets_needs_mfa():
    case = fresh_case()
    result = case.apply(event("withdrawn"), {"type": "human_session", "aal": 1, "caps": ["admin"]}, now=NOW)
    assert not result.ok and result.code == "needs_mfa" and _unchanged(case)


def test_an_event_for_a_stale_record_version_is_refused_with_ce_version_and_changes_nothing():
    case = fresh_case()
    result = case.apply(event("stale_version"), actor("human_admin"), now=NOW)
    assert not result.ok and result.code == "CE_VERSION" and result.text == F1C_TEXTS["CE_VERSION"] and _unchanged(case) and case.audit.rows == ()


def test_an_event_for_a_version_that_does_not_exist_yet_is_also_stale():
    ev = event("withdrawn")
    ev["record_version"] = 9
    assert fresh_case().apply(ev, actor("human_admin"), now=NOW).code == "CE_VERSION"


def test_an_unknown_event_kind_is_refused_with_ce_kind_and_changes_nothing():
    case = fresh_case()
    result = case.apply(event("unknown_kind"), actor("human_admin"), now=NOW)
    assert not result.ok and result.code == "CE_KIND" and result.text == F1C_TEXTS["CE_KIND"] and _unchanged(case)


def test_the_actor_gate_runs_first_so_a_script_sending_an_unknown_kind_learns_nothing_about_kinds():
    assert fresh_case().apply(event("unknown_kind"), actor("script"), now=NOW).code == "needs_human_session"
    assert fresh_case().apply({"kind": "deceased"}, actor("human_viewer"), now=NOW).code == "not_permitted"
    assert fresh_case().apply("not an event", actor("script"), now=NOW).code == "needs_human_session"


def test_replaying_the_same_event_id_is_idempotent_no_new_rows_no_new_version_no_second_notice():
    case = fresh_case()
    first = case.apply(event("withdrawn"), actor("human_admin"), now=NOW)
    rows, version, notices, receipts = len(case.audit.rows), case.head.record_version, len(case.notices), len(case.receipts)
    again = case.apply(event("withdrawn"), actor("human_admin"), now=NOW)
    assert again.ok and again.code == "IDEMPOTENT" and again.replayed and again.receipts == first.receipts and again.notice is None
    assert (len(case.audit.rows), case.head.record_version, len(case.notices), len(case.receipts)) == (rows, version, notices, receipts)


def test_a_replay_is_recognised_even_though_the_record_version_has_moved_on():
    case = fresh_case()
    case.apply(event("scope_watch"), actor("human_admin"), now=NOW)
    assert event("scope_watch")["record_version"] == 3 and case.head.record_version == 4
    assert case.apply(event("scope_watch"), actor("human_admin"), now=NOW).code == "IDEMPOTENT"


def test_a_replay_by_a_script_is_refused_at_the_actor_gate_and_so_reveals_nothing_about_event_ids():
    case = fresh_case()
    case.apply(event("withdrawn"), actor("human_admin"), now=NOW)
    assert case.apply(event("withdrawn"), actor("script"), now=NOW).code == "needs_human_session"


def test_the_same_event_id_with_other_content_is_not_a_replay():
    case = fresh_case()
    case.apply(event("scope_watch"), actor("human_admin"), now=NOW)
    other = event("scope_watch")
    other["scope_removed"] = ["sharing"]
    result = case.apply(other, actor("human_admin"), now=NOW)
    assert not result.ok and result.code == "CE_KIND" and case.head.record_version == 4 and case.head.platform_uses.sharing_level == 1


def test_a_second_withdrawal_with_a_new_id_is_refused_by_the_amendment_rule_with_the_not_active_code():
    case = fresh_case()
    case.apply(event("withdrawn"), actor("human_admin"), now=NOW)
    ev = event("withdrawn")
    ev.update(event_id="ce_synth99", record_version=4)
    result = case.apply(ev, actor("human_admin"), now=NOW)
    assert not result.ok and result.code == "GOV_NOT_ACTIVE" and case.head.record_version == 4 and case.head.status == "revoked"


def test_a_withdrawal_after_expiry_is_still_accepted_because_the_person_withdrew():
    case = fresh_case()
    case.apply(event("expired"), actor("system"), now=NOW)
    ev = event("withdrawn")
    ev.update(event_id="ce_synth98", record_version=4)
    assert case.apply(ev, actor("human_admin"), now=NOW).ok and case.head.status == "revoked"


def test_the_system_may_send_the_expiry_event_and_nothing_else():
    case = fresh_case()
    assert case.apply(event("withdrawn"), actor("system"), now=NOW).code == "needs_human_session"
    assert case.apply(event("scope_watch"), actor("system"), now=NOW).code == "needs_human_session"
    assert case.apply(event("expired"), actor("system"), now=NOW).ok


def test_a_human_admin_may_also_send_the_expiry_event():
    assert fresh_case().apply(event("expired"), actor("human_admin"), now=NOW).ok


@pytest.mark.parametrize(
    "patch",
    [
        {"event_id": ""},
        {"event_id": "has space"},
        {"event_id": "x" * 65},
        {"event_id": 7},
        {"record_version": True},
        {"record_version": "3"},
        {"record_version": 0},
        {"effective_at": "2026-12-23"},
        {"effective_at": "2026-12-23T25:00:00Z"},
        {"effective_at": 5},
        {"note": "free text"},
        {"scope_removed": ["sharing"]},
        {"recontact": "yes"},
        {"relative_ref": "m3"},
        {"kind": None},
        {"kind": "Withdrawn"},
    ],
)
def test_a_malformed_withdrawal_is_refused_with_ce_kind(patch):
    ev = event("withdrawn")
    ev.update(patch)
    case = fresh_case()
    assert case.apply(ev, actor("human_admin"), now=NOW).code == "CE_KIND" and _unchanged(case)


@pytest.mark.parametrize(
    "key, patch",
    [
        ("scope_watch", {"scope_removed": []}),
        ("scope_watch", {"scope_removed": ["everything"]}),
        ("scope_watch", {"scope_removed": ["sharing", "sharing"]}),
        ("scope_watch", {"scope_removed": "sharing"}),
        ("recontact", {"recontact": "maybe"}),
        ("recontact", {"recontact": None}),
        ("relative", {"relative_ref": None}),
        ("relative", {"relative_ref": "m 3"}),
    ],
)
def test_a_malformed_event_of_each_other_kind_is_refused_with_ce_kind(key, patch):
    ev = event(key)
    ev.update(patch)
    assert fresh_case().apply(ev, actor("human_admin"), now=NOW).code == "CE_KIND"


def test_parse_event_accepts_every_scenario_event_that_is_well_formed():
    for key, ev in scenario()["events"].items():
        assert (parse_event(ev) is None) == (key == "unknown_kind"), key


def test_the_actor_gate_reads_a_malformed_actor_as_no_human():
    assert human_gate(parse_actor(None)) == "needs_human_session"
    assert human_gate(parse_actor({"type": "human_session", "aal": True, "caps": ["admin"]})) == "needs_mfa"
    assert human_gate(parse_actor({"type": "human_session", "aal": 2, "caps": "admin"})) == "not_permitted"
    assert human_gate(Actor(type="human_session", aal=3, caps=("admin",))) is None
    assert human_gate(Actor(type="system"), system_ok=True) is None and human_gate(Actor(type="system")) == "needs_human_session"


def test_the_texts_for_every_refusal_exist_and_pass_the_stand_in_lint():
    codes = ["CE_VERSION", "CE_KIND", "needs_human_session", "needs_mfa", "not_permitted", "GOV_NOT_ACTIVE", "audit_unavailable", "not_due"]
    from genoarch_entry.texts import f1c_text

    for code in codes:
        text = f1c_text(code)
        assert text and not stand_in_hits(text) and "{" not in text
    assert set(EXTRA_TEXTS) == {"needs_mfa", "not_permitted", "GOV_NOT_ACTIVE", "not_due", "audit_unavailable"}


def test_an_event_that_arrives_as_a_model_is_read_like_a_dictionary():
    ev = parse_event(event("withdrawn"))
    assert ev is not None and parse_event(ev) == ev
    assert fresh_case().apply(ev, actor("human_admin"), now=NOW).ok


def test_the_scenario_fixture_matches_the_specifications_original_artefacts_actors_and_events():
    import json

    from ._helpers import FIXTURES

    original = json.loads((FIXTURES / "consent_scenario.synthetic.json").read_text(encoding="utf-8"))
    sc = scenario()
    assert sc["artefacts"] == original["artefacts"] and sc["actors"] == original["actors"] and sc["events"] == original["events"]
    assert copy.deepcopy(original["cgr"]["record_version"]) == sc["chain"][-1]["record_version"] == 3
