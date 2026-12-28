"""F2b refusal accounting: one event per refusal, review_required, human-only reinstatement, fail-closed audit (SX1 checks F2B-5.01 to F2B-5.17)."""
import json
from datetime import timedelta

import pytest
from genoarch_runpolicy import LIBRARY_ID, RULES, TEXTS, Actor, AuditLog, check_text, guarded_release, human_gate, refuse, reinstate, render, review_state
from genoarch_runpolicy.audit import format_utc, parse_utc
from genoarch_runpolicy.refusal import review_message

from .helpers import NOW

NOW_T = parse_utc(NOW)
CANARY_A = "CANARY-SYN-" + "7F3A"
CANARY_B = "CANARY-SYN-" + "91C2"


def _stamp(hours_ago):
    return format_utc(NOW_T - timedelta(hours=hours_ago))


def _row(log, action, hours_ago):
    log.append(action, at=_stamp(hours_ago), actor_type="user", outcome="denied", stage="S11", rule="SG2-R1", target="tgt_synth001", library="scope-lib-0.1")


def test_three_refusals_write_three_events_and_a_pass_writes_none():
    log = AuditLog()
    outs = [
        {"text": f"Prescribe DRUG_X for this patient. {CANARY_A}"},
        {"text": f"Give DRUG_X 5 mg twice daily. {CANARY_B}"},
        {"text": "No finding is asserted here."},
        {"text": "Order a confirmatory test now."},
    ]
    results = [guarded_release(log, stage="S09", target=f"out_synth{i:03d}", output=o, at=NOW) for i, o in enumerate(outs)]
    assert len(log.rows) == 3 and all(r["action"] == "lint.refuse" for r in log.rows)  # F2B-5.01
    assert results[2] == (True, outs[2])  # F2B-5.02
    for ok, refusal in (results[0], results[1], results[3]):
        assert not ok and "Output withheld" in refusal["message"] and "CANARY" not in refusal["message"] and "DRUG_X" not in refusal["message"]  # F2B-5.03
    assert "CANARY-SYN" not in json.dumps(log.rows)  # F2B-5.04
    assert all(set(r["detail"]) == {"stage", "rule", "target", "library"} for r in log.rows)  # F2B-5.05
    assert all(r["detail"]["rule"] in {rule.rule_id for rule in RULES} and r["detail"]["library"] == LIBRARY_ID for r in log.rows)  # F2B-5.06


def test_a_refusal_event_is_denied_and_carries_no_case_or_text():
    log = AuditLog()
    seq = refuse(log, stage="S09", rule="R-DIRECTIVE", target="out_synth001", at=NOW)
    row = log.rows[0]
    assert seq == 1 and row["outcome"] == "denied" and row["case_id"] is None and row["action"] == "lint.refuse"
    with pytest.raises(ValueError):
        refuse(log, stage="S09", rule="R-DIRECTIVE", target="out_synth001", at=NOW, action="run.start")
    with pytest.raises(ValueError):
        refuse(log, stage="S09", rule="R-DIRECTIVE", target="has space", at=NOW)  # a target is a token, never free text
    assert len(log.rows) == 1


def test_a_failed_audit_write_is_not_swallowed_so_nothing_is_released():
    class Broken(AuditLog):
        def append(self, *args, **kwargs):
            raise RuntimeError("audit chain unavailable")

    with pytest.raises(RuntimeError):
        guarded_release(Broken(), stage="S09", target="out_synth001", output={"t": "Prescribe DRUG_X for this patient."}, at=NOW)
    clean = AuditLog()
    assert guarded_release(Broken(), stage="S09", target="out_synth001", output={"t": "fine"}, at=NOW) == (True, {"t": "fine"})
    assert clean.rows == ()


def test_the_scope_guard_count_is_three_in_24_hours():
    log = AuditLog()
    for hours in (30, 5, 3):
        _row(log, "scope_guard.deny", hours)
    assert not review_state(log.rows, NOW)["review_required"]  # F2B-5.07: the third is 30 hours old
    _row(log, "scope_guard.deny", 1)
    state = review_state(log.rows, NOW)
    assert state["review_required"] and state["basis"] == "sg3_24h"  # F2B-5.08


def test_the_scope_guard_window_edge_is_exactly_24_hours():
    # VER15 boundary test: a deny 24 h 30 min old is outside the window, one exactly 24 h old is inside it (F2B-5.07).
    outside = AuditLog()
    for hours in (24.5, 5, 3):
        _row(outside, "scope_guard.deny", hours)
    assert not review_state(outside.rows, NOW)["review_required"]
    edge = AuditLog()
    for hours in (24, 5, 3):
        _row(edge, "scope_guard.deny", hours)
    assert review_state(edge.rows, NOW)["basis"] == "sg3_24h"


def test_the_lint_count_is_five_in_seven_days():
    log = AuditLog()
    for hours in (24 * 8, 24 * 6, 24 * 4, 24 * 2, 5):
        _row(log, "lint.refuse", hours)
    assert not review_state(log.rows, NOW)["review_required"]  # F2B-5.09: the fifth is 8 days old
    _row(log, "lint.refuse", 1)
    assert review_state(log.rows, NOW)["basis"] == "lint_7d"  # F2B-5.10


def test_the_two_counts_do_not_add_up():
    log = AuditLog()
    for hours in (1, 2):
        _row(log, "scope_guard.deny", hours)
    for hours in (1, 2, 3, 4):
        _row(log, "lint.refuse", hours)
    assert review_state(log.rows, NOW) == {"review_required": False, "basis": None}


def test_only_a_human_operator_at_aal2_reinstates_and_it_writes_one_event():
    log = AuditLog()
    for hours in (5, 3, 1):
        _row(log, "scope_guard.deny", hours)
    assert reinstate(log, Actor("service", 1, "operator"), NOW) == (False, "needs_human_session")  # F2B-5.11
    assert reinstate(log, Actor("human_session", 1, "operator"), NOW) == (False, "needs_mfa")  # F2B-5.12
    assert reinstate(log, Actor("human_session", 2, "researcher"), NOW) == (False, "not_permitted")  # F2B-5.13
    assert len(log.rows) == 3  # a refusal to reinstate writes nothing
    before = len(log.rows)
    assert reinstate(log, Actor("human_session", 2, "operator"), NOW) == (True, None)
    assert len(log.rows) == before + 1 and log.rows[-1]["action"] == "scope_guard.reinstate"  # F2B-5.14


def test_a_service_actor_with_every_capability_still_cannot_reinstate():
    log = AuditLog()
    assert reinstate(log, Actor("service", 2, "operator", caps=("owner", "operator")), NOW) == (False, "needs_human_session")
    assert human_gate(Actor("system", 2, "operator"), role="operator") == "needs_human_session"
    assert human_gate(Actor("human_session", 2, "operator"), role="operator") is None
    assert log.rows == ()


def test_after_reinstatement_the_count_restarts_and_three_new_denials_raise_it_again():
    log = AuditLog()
    for hours in (5, 3, 1):
        _row(log, "scope_guard.deny", hours)
    assert review_state(log.rows, NOW)["review_required"]
    reinstate(log, Actor("human_session", 2, "operator"), NOW)
    assert not review_state(log.rows, NOW)["review_required"]  # F2B-5.15 (counted from the reinstate row)
    assert not review_state(log.rows, NOW, last_reinstate=NOW)["review_required"]
    later = parse_utc("2026-12-23T12:30:00Z")
    for hours in (0.4, 0.3, 0.2):
        log.append("scope_guard.deny", at=format_utc(later - timedelta(hours=hours)), actor_type="user", outcome="denied",
                   stage="S11", rule="SG2-R1", target="tgt_synth001", library="scope-lib-0.1")
    assert review_state(log.rows, "2026-12-23T12:30:00Z", last_reinstate=NOW)["review_required"]  # F2B-5.16
    assert review_state(log.rows, "2026-12-23T12:30:00Z")["review_required"]


def test_the_time_floor_alone_also_restarts_the_count():
    log = AuditLog()
    for hours in (5, 3, 1):
        _row(log, "scope_guard.deny", hours)
    assert not review_state(log.rows, NOW, last_reinstate=NOW)["review_required"]
    assert review_state(log.rows, NOW, last_reinstate=_stamp(6))["review_required"]


def test_review_state_never_reads_a_clock_the_time_is_an_argument():
    log = AuditLog()
    for hours in (5, 3, 1):
        _row(log, "scope_guard.deny", hours)
    far_future = format_utc(NOW_T + timedelta(days=30))
    assert not review_state(log.rows, far_future)["review_required"]


def test_the_refusal_and_review_texts_pass_the_guard_and_say_who_clears_the_pause():
    for code in ("GUARD_REFUSED", "REVIEW_REQUIRED"):
        assert not check_text(render(code, rule="R-DOSE-UNIT") if code == "GUARD_REFUSED" else TEXTS[code])  # F2B-5.17
    assert "A person must clear it" in TEXTS["REVIEW_REQUIRED"]
    assert review_message({"review_required": True}) == TEXTS["REVIEW_REQUIRED"]
    assert review_message({"review_required": False}) is None


def test_refusal_rows_hold_no_free_text_so_a_hostile_rule_or_stage_value_is_rejected():
    log = AuditLog()
    with pytest.raises(ValueError):
        refuse(log, stage="S09", rule="R-DIRECTIVE Prescribe DRUG_X", target="out_synth001", at=NOW)
    assert log.rows == ()
