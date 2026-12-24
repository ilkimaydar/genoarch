"""Edge cases of the verdict rules and the engine that the first mutation self-check run showed were not pinned down by any test."""
from __future__ import annotations

import pytest
from genoarch_qa import engine, golden, rules, wording
from genoarch_qa.engine import MeasurementError
from genoarch_qa.models import GoldenCase, LeakageRecord
from pydantic import ValidationError

from . import _helpers as h
from .test_rules_engine import PINS, ZERO, crit, meas

OTHER = {"hpo": "release C (synthetic)"}


# ---- PIN_DRIFT voids a row whatever status it is written with --------------------------------------------------------------------------------
@pytest.mark.parametrize("cls", ["blocker", "fail_closed", "blocked_allowed", "report_only"])
@pytest.mark.parametrize("status", ["PASS", "FALLBACK", "REPORTED", "BLOCKED", "NOT_RUN"])
def test_a_pin_drift_reason_abstains_for_every_class_and_every_status_but_fail(cls, status):
    assert rules.row_level(cls, status, "PIN_DRIFT") == rules.LEVEL_ABSTAIN


@pytest.mark.parametrize("cls", ["blocker", "fail_closed", "blocked_allowed", "report_only"])
def test_a_failing_gating_row_holds_but_a_failing_report_only_row_never_changes_the_verdict(cls):
    assert rules.row_level(cls, "FAIL", None) == (rules.LEVEL_NONE if cls == "report_only" else rules.LEVEL_HOLD)


def test_decide_abstains_for_a_blocked_allowed_row_that_carries_pin_drift():
    assert rules.decide([("blocked_allowed", "BLOCKED", "PIN_DRIFT")]) == "ABSTAINED_NO_DECISION"
    assert rules.decide([("blocked_allowed", "BLOCKED", "LABELS_UNOBTAINABLE")]) == "RELEASE"


# ---- first_abstaining skips rows that hold --------------------------------------------------------------------------------------------------
def test_first_abstaining_skips_a_failing_row_and_a_passing_row():
    rows = [("A", "blocker", "FAIL", None), ("B", "blocker", "PASS", None), ("C", "blocker", "NOT_RUN", "OWNER_INPUT_MISSING"),
            ("D", "blocker", "NOT_RUN", "NOT_RUN")]
    assert rules.first_abstaining(rows) == rows[2]


def test_first_abstaining_ignores_a_report_only_not_run_row():
    rows = [("A", "report_only", "NOT_RUN", "NOT_RUN"), ("B", "blocker", "NOT_RUN", "NOT_RUN")]
    assert rules.first_abstaining(rows) == rows[1]
    assert rules.first_abstaining(rows[:1]) is None


# ---- a threshold that is UNSET makes a gating row unjudgeable, for every gating class -------------------------------------------------------
@pytest.mark.parametrize("cls", ["blocker", "fail_closed", "blocked_allowed"])
@pytest.mark.parametrize("status", ["PASS", "FAIL", "FALLBACK"])
def test_an_unset_threshold_is_never_judged_on_a_gating_class(cls, status):
    row = engine.row_for(crit(cls=cls, status="UNSET"), meas(status=status), PINS)
    assert (row.status, row.reason_code, row.measured) == ("NOT_RUN", "OWNER_INPUT_MISSING", None)


@pytest.mark.parametrize("cls", ["blocker", "fail_closed", "blocked_allowed"])
def test_a_set_threshold_is_judged_on_a_gating_class(cls):
    row = engine.row_for(crit(cls=cls, status="SET"), meas(status="PASS"), PINS)
    assert (row.status, row.reason_code) == ("PASS", None)


def test_an_unset_threshold_does_not_stop_a_report_only_row():
    row = engine.row_for(crit(cls="report_only", status="UNSET"), meas(status="REPORTED", measured=0.4), PINS)
    assert (row.status, row.measured) == ("REPORTED", 0.4)


def test_a_fallback_on_an_unset_threshold_is_also_not_judged():
    row = engine.row_for(crit(cls="fail_closed", status="UNSET"), meas(status="FALLBACK"), PINS)
    assert row.reason_code == "OWNER_INPUT_MISSING"


# ---- a measurement on other pins is voided, whatever it says ---------------------------------------------------------------------------------
@pytest.mark.parametrize(("cls", "status"), [("blocker", "PASS"), ("blocker", "FAIL"), ("fail_closed", "FALLBACK"), ("fail_closed", "FAIL"),
                                             ("blocked_allowed", "BLOCKED"), ("report_only", "REPORTED")])
def test_a_measurement_on_other_pins_is_voided_even_when_it_failed(cls, status):
    reason = "LABELS_UNOBTAINABLE" if status == "BLOCKED" else None
    row = engine.row_for(crit(cls=cls), meas(status=status, reason=reason, pins=OTHER), PINS)
    assert (row.status, row.reason_code, row.measured) == ("NOT_RUN", "PIN_DRIFT", None)
    assert row.note.startswith("measured on other pins")


def test_a_failing_measurement_on_other_pins_cannot_hold_the_release():
    rows = engine.assemble_rows([crit()], [meas(status="FAIL", pins=OTHER)], PINS)
    verdict = engine.build_verdict("R1-x", "R1", PINS, rows, ZERO)
    assert verdict.verdict == "ABSTAINED_NO_DECISION" and "(PIN_DRIFT)" in verdict.message


def test_a_not_run_measurement_keeps_its_own_reason_even_on_other_pins():
    row = engine.row_for(crit(), meas(status="NOT_RUN", reason="OWNER_INPUT_MISSING", pins=OTHER), PINS)
    assert row.reason_code == "OWNER_INPUT_MISSING"


def test_a_measurement_for_a_criterion_with_no_test_is_refused_with_the_registry_reason():
    with pytest.raises(MeasurementError, match="no acceptance test"):
        engine.row_for(crit(test=False, status="UNSET"), meas(), PINS)


# ---- blocking_rows tells a hold from an abstention -------------------------------------------------------------------------------------------
def test_blocking_rows_labels_a_hold_and_an_abstention_apart():
    rows = engine.assemble_rows([crit("A"), crit("B"), crit("C")], [meas("A", status="FAIL"), meas("B", status="PASS")], PINS)
    verdict = engine.build_verdict("R1-x", "R1", PINS, rows, ZERO)
    blocks = dict(engine.blocking_rows(verdict))
    assert set(blocks) == {"A", "C"}
    assert blocks["A"] == "HOLD: blocker FAIL" and blocks["C"] == "ABSTAIN: blocker NOT_RUN (NOT_RUN)"


def test_blocking_rows_lists_unattributed_golden_changes_and_nothing_for_a_release():
    rows = engine.assemble_rows([crit("A")], [meas("A")], PINS)
    held = engine.build_verdict("R1-x", "R1", PINS, rows, ZERO.model_copy(update={"changed_unattributed": 2}))
    assert engine.blocking_rows(held) == [("golden_diff", "HOLD: 2 unattributed golden change(s)")]
    assert engine.blocking_rows(engine.build_verdict("R1-x", "R1", PINS, rows, ZERO)) == []


# ---- golden comparison and updates -----------------------------------------------------------------------------------------------------------
def test_a_case_with_no_stored_hash_is_judged_by_its_field_rules():
    case = GoldenCase.model_validate(h.case(expected={"fields": [{"path": "score", "rule": "exact", "value": 1}]}))
    wrong, right = golden.compare_case(case, {"score": 2}), golden.compare_case(case, {"score": 1})
    assert (wrong.identical, wrong.hash_match) == (False, None)
    assert (right.identical, right.hash_match) == (True, None)


def test_an_update_needs_a_commit_for_the_update_and_a_commit_for_the_code_under_test():
    old, new = "sha256:" + "a" * 64, "sha256:" + "b" * 64
    apart = "the update must be a commit apart from the code under test"
    assert golden.update_refusals(old, new, ["owner"], "why", "u1", "") == [apart]
    assert golden.update_refusals(old, new, ["owner"], "why", "", "c1") == [apart]
    assert golden.update_refusals(old, new, ["owner"], "why", "c1", "c1") == [apart]
    assert golden.update_refusals(old, new, ["owner"], "why", "u1", "c1") == []


def test_an_abs_tol_rule_without_a_tolerance_fails_cleanly_instead_of_raising():
    assert golden.values_match("abs_tol", 1.0, None, 1.0) == (False, "the rule needs a number and an abs_tol")
    assert golden.values_match("abs_tol", "1", 0.1, 1.0)[0] is False


# ---- wording ---------------------------------------------------------------------------------------------------------------------------------
def test_a_strict_figure_far_before_the_headline_is_not_beside_it():
    text = "Strict disease top-1 is 0.232 (leave-publication-out).\n" + "filler words. " * 80 + "\nDisease top-1 reached 0.613 (own paper).\n"
    assert [f.code for f in wording.check_headline_pair(text)] == ["HEADLINE_WITHOUT_STRICT"]
    assert wording.check_headline_pair(text, window=2000) == []


def test_the_hpo_version_and_the_date_must_appear_on_one_line():
    headings = "".join(f"## {name}\n" for name in ("Added", "Changed", "Deprecated", "Removed", "Fixed", "Security", "Numbers that moved"))
    notice = "For research use only."
    split = headings + notice + "\nHPO release B (synthetic)\nbuilt on 2026-01-01 with HPO tools\n"
    joined = headings + notice + "\nHPO release B (synthetic) dated 2026-01-01\n"
    assert [f.code for f in wording.lint_release_notes(split, notice, "release B (synthetic)", "2026-01-01")] == ["HPO_MISSING"]
    assert wording.lint_release_notes(joined, notice, "release B (synthetic)", "2026-01-01") == []


# ---- the overlap-share difference of a leakage record is compared to float precision, not to a loose tolerance -----------------------------------
@pytest.mark.parametrize(("given", "accepted"), [(0.2, True), (0.2 + 1e-12, True), (0.2000001, False), (0.1999, False), (0.2005, False)])
def test_lk02_the_stored_difference_must_equal_the_shares_difference_to_float_precision(given, accepted):
    doc = h.deep(h.record())
    doc["shift_check"]["overlap_share_difference"] = given
    if accepted:
        LeakageRecord.model_validate(doc)
    else:
        with pytest.raises(ValidationError) as caught:
            LeakageRecord.model_validate(doc)
        assert caught.value.errors()[0]["type"] == "LK-02"
