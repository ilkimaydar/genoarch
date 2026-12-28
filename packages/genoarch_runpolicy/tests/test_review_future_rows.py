"""VER15-24: `review_state` counts audit rows dated after the clock it is given. The cautious direction is pinned here.

A row whose time is later than `now` has a negative age. The window test is `now - at <= window`, so a negative age is inside the window and the row counts:
three `scope_guard.deny` rows dated in 2027 against a clock of 2026-12-23 set `review_required`. The review of this package suggested ignoring such rows or
flagging them. Ignoring them would lower the flag exactly when a clock is wrong (the less cautious way). A flag would add a key to a result that tests and the
SL06 hook read by equality. Neither is done here; the count stays as it is and these tests keep it from changing by accident. Whether a wrong clock should
also be reported is a separate choice for the owner or the SL06 hook (UNVERIFIED, not decided here).
"""
from datetime import timedelta

from genoarch_runpolicy import Actor, AuditLog, reinstate, review_state
from genoarch_runpolicy.audit import format_utc, parse_utc

from .helpers import NOW

NOW_T = parse_utc(NOW)


def _later(log, action, hours_after_now):
    log.append(action, at=format_utc(NOW_T + timedelta(hours=hours_after_now)), actor_type="user", outcome="denied", stage="S11", rule="SG2-R1",
               target="tgt_synth001", library="scope-lib-0.1")


def test_three_deny_rows_dated_after_the_clock_still_set_review_required():
    log = AuditLog()
    for hours in (24 * 30, 24 * 30 + 1, 24 * 30 + 2):
        _later(log, "scope_guard.deny", hours)
    assert review_state(log.rows, NOW) == {"review_required": True, "basis": "sg3_24h"}


def test_five_lint_refusals_dated_after_the_clock_still_set_review_required():
    log = AuditLog()
    for hours in (1, 2, 3, 4, 5):
        _later(log, "lint.refuse", hours)
    assert review_state(log.rows, NOW) == {"review_required": True, "basis": "lint_7d"}


def test_two_deny_rows_dated_after_the_clock_are_not_enough_so_a_later_row_counts_once_like_any_other():
    log = AuditLog()
    for hours in (24 * 30, 24 * 30 + 1):
        _later(log, "scope_guard.deny", hours)
    assert review_state(log.rows, NOW) == {"review_required": False, "basis": None}
    _later(log, "scope_guard.deny", 24 * 30 + 2)
    assert review_state(log.rows, NOW)["review_required"]


def test_rows_dated_after_the_clock_and_written_after_a_reinstatement_still_count():
    log = AuditLog()
    assert reinstate(log, Actor("human_session", 2, "operator"), NOW) == (True, None)
    for hours in (24 * 30, 24 * 30 + 1, 24 * 30 + 2):
        _later(log, "scope_guard.deny", hours)
    assert review_state(log.rows, NOW)["review_required"]
    assert review_state(log.rows, NOW, last_reinstate=NOW) == {"review_required": True, "basis": "sg3_24h"}
