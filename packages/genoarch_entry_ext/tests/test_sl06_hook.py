"""SX1-18 / SX1-D7: the SL06 hook for the review flag."""

from datetime import timedelta

import pytest
from genoarch_dag import GateRequest, Placement
from genoarch_entry_ext import sl06_hook as S
from genoarch_entry_ext.budget_adapters import DEFAULT_ALIASES
from genoarch_entry_ext.registry import UnifiedAuditLog
from genoarch_runpolicy import Actor, reinstate, review_state
from genoarch_runpolicy.texts import render

NOW = "2026-12-25T12:00:00Z"


def deny_rows(log, hours):
    for h in hours:
        at = "2026-12-25T%02d:00:00Z" % h
        log.append("scope_guard.deny", at=at, actor_type="user", outcome="denied", stage="S11", rule="R-1", target="out", library="lib")


def test_label_and_defaults():
    assert S.DEFAULT_THRESHOLDS.scope_deny_limit == 3 and S.DEFAULT_THRESHOLDS.lint_refuse_limit == 5
    log = UnifiedAuditLog()
    assert S.sl06_decision("S11", log.rows, NOW).labels == ("DEFAULT_ASSUMED SX1-D7(a)",)


def test_three_denials_in_24_hours_pause_the_compound_steps_and_only_those():
    log = UnifiedAuditLog()
    deny_rows(log, (8, 9, 10))
    for stage in ("S11", "S12", "S13"):
        out = S.sl06_decision(stage, log.rows, NOW)
        assert (out.allow, out.reason, out.basis) == (False, "scope_guard", "sg3_24h") and out.text == render("REVIEW_REQUIRED")
    for stage in ("S01", "S09", "S14", "phenotype_rank", "an_unknown_stage"):
        assert S.sl06_decision(stage, log.rows, NOW).allow is True  # "Other steps are not affected"


def test_two_denials_do_not_pause_and_the_window_is_24_hours():
    log = UnifiedAuditLog()
    deny_rows(log, (8, 9))
    assert S.sl06_decision("S11", log.rows, NOW).allow
    old = UnifiedAuditLog()
    old.append("scope_guard.deny", at="2026-12-23T08:00:00Z", actor_type="user", outcome="denied", stage="S11", rule="R-1", target="out", library="lib")
    deny_rows(old, (9, 10))
    assert S.sl06_decision("S11", old.rows, NOW).allow  # the oldest is more than 24 hours back


def test_five_lint_refusals_in_seven_days_pause_the_steps():
    log = UnifiedAuditLog()
    for day in range(20, 25):
        log.append("lint.refuse", at="2026-12-%02dT09:00:00Z" % day, actor_type="user", outcome="denied", stage="S15", rule="R-1", target="out", library="lib")
    out = S.sl06_decision("S12", log.rows, NOW)
    assert out.allow is False and out.basis == "lint_7d"


def test_only_a_human_operator_clears_it_and_the_count_restarts():
    log = UnifiedAuditLog()
    deny_rows(log, (8, 9, 10))
    ok, code = reinstate(log, Actor("service", 2, "operator"), "2026-12-25T11:00:00Z")
    assert (ok, code) == (False, "needs_human_session") and S.sl06_decision("S11", log.rows, NOW).allow is False
    ok, code = reinstate(log, Actor("human_session", 2, "operator"), "2026-12-25T11:00:00Z")
    assert ok and S.sl06_decision("S11", log.rows, NOW).allow is True
    assert log.verify() == []  # the guard class row written by the runpolicy package is accepted by the merged registry


def test_the_alias_table_is_read_for_the_spelling_of_a_paused_step():
    aliases = DEFAULT_ALIASES.with_alias("synth_repurposing", "S11")
    log = UnifiedAuditLog()
    deny_rows(log, (8, 9, 10))
    assert S.sl06_decision("synth_repurposing", log.rows, NOW, aliases=aliases).allow is False
    assert S.sl06_decision("synth_repurposing", log.rows, NOW).allow is True  # unknown here, so not a compound step (the spelling is the stage table's job)


def test_option_b_stricter_thresholds_change_the_output_and_agree_with_the_default_when_equal():
    log = UnifiedAuditLog()
    deny_rows(log, (9, 10))
    strict = S.Thresholds(scope_deny_limit=2)
    assert S.sl06_decision("S11", log.rows, NOW).allow is True
    assert S.sl06_decision("S11", log.rows, NOW, thresholds=strict).allow is False
    same_by_hand = S.Thresholds(3, timedelta(hours=24), 5, timedelta(days=7))
    assert same_by_hand == S.DEFAULT_THRESHOLDS  # equal values take the delegated path
    hand = S.Thresholds(3, timedelta(hours=24), 5, timedelta(days=7, seconds=1))  # forces the hand count with the same effective rule for these rows
    for hours in ((8,), (8, 9), (8, 9, 10)):
        rows = UnifiedAuditLog()
        deny_rows(rows, hours)
        assert S.review_state_for(rows.rows, NOW, hand) == review_state(rows.rows, NOW)


def test_the_gate_form_uses_injected_rows_and_clock():
    log = UnifiedAuditLog()
    deny_rows(log, (8, 9, 10))
    gate = S.review_gate(lambda: log.rows, lambda: NOW)
    request = lambda stage: GateRequest("run_synth0001", stage, "1", "gov_synth0001", Placement.T1_API, (), None, "g0")  # noqa: E731
    denied = gate(request("S11"))
    assert denied.allowed is False and denied.code == "GOV_REVIEW_REQUIRED" and denied.resolves_with == "reinstate"
    assert gate(request("S06")).allowed is True


def test_a_time_that_is_not_utc_text_is_refused():
    with pytest.raises(ValueError):
        S.sl06_decision("S11", [], "now", thresholds=S.Thresholds(scope_deny_limit=2))
