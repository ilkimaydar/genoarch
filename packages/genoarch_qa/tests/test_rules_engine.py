"""The SL10 verdict rules and the engine that builds rows: a decision table written by hand, then each engine behaviour on small invented registries."""
from __future__ import annotations

import json

import pytest

from genoarch_qa import engine, rules
from genoarch_qa.engine import Measurement, MeasurementError
from genoarch_qa.models import GateVerdict, GoldenDiff
from genoarch_qa.registry import Criterion, RegistryFile, criteria_for, load_registry

ZERO = GoldenDiff(identical=0, changed_attributed=0, changed_unattributed=0)
PINS = {"hpo": "release B (synthetic)"}


def crit(cid="C-1", cls="blocker", status="SET", test=True, target="R1", alpha=None) -> Criterion:
    return Criterion.model_validate({
        "criterion_id": cid, "stage": "S01", "target": target, "class": cls, "alpha": alpha,
        "threshold_ref": {"spec": "S01", "section": "8", "text": "invented threshold"}, "threshold_status": status,
        "threshold_basis": "left open in the invented spec" if status == "UNSET" else None, "id_source": "spec", "test_exists": test, "class_basis": "invented"})


def meas(cid="C-1", status="PASS", measured="ok", reason=None, pins=None, note=None) -> Measurement:
    return Measurement(criterion_id=cid, status=status, measured=None if status in ("NOT_RUN", "BLOCKED") else measured, reason_code=reason,
                       pins=PINS if pins is None else pins, note=note)


# ---- the decision table -----------------------------------------------------------------------------------------------------------------------
TABLE = [
    ("blocker", "PASS", None, "RELEASE"), ("blocker", "FAIL", None, "HOLD"), ("blocker", "NOT_RUN", "NOT_RUN", "ABSTAINED_NO_DECISION"),
    ("blocker", "NOT_RUN", "PIN_DRIFT", "ABSTAINED_NO_DECISION"), ("blocker", "NOT_RUN", "OWNER_INPUT_MISSING", "ABSTAINED_NO_DECISION"),
    ("blocker", "BLOCKED", "LABELS_UNOBTAINABLE", "ABSTAINED_NO_DECISION"),
    ("fail_closed", "PASS", None, "RELEASE"), ("fail_closed", "FALLBACK", None, "RELEASE"), ("fail_closed", "FAIL", None, "HOLD"),
    ("fail_closed", "NOT_RUN", "PIN_DRIFT", "ABSTAINED_NO_DECISION"), ("fail_closed", "BLOCKED", "LABELS_UNOBTAINABLE", "ABSTAINED_NO_DECISION"),
    ("blocked_allowed", "PASS", None, "RELEASE"), ("blocked_allowed", "BLOCKED", "LABELS_UNOBTAINABLE", "RELEASE"), ("blocked_allowed", "FAIL", None, "HOLD"),
    ("blocked_allowed", "NOT_RUN", "NOT_RUN", "ABSTAINED_NO_DECISION"),
    ("report_only", "REPORTED", None, "RELEASE"), ("report_only", "NOT_RUN", "NOT_RUN", "RELEASE"),
    ("report_only", "NOT_RUN", "PIN_DRIFT", "ABSTAINED_NO_DECISION"),
]


@pytest.mark.parametrize(("cls", "status", "reason", "expected"), TABLE)
def test_single_row_decision_table(cls, status, reason, expected):
    assert rules.decide([(cls, status, reason)]) == expected


def test_no_rows_and_no_golden_change_release():
    assert rules.decide([]) == "RELEASE"


def test_unattributed_golden_change_holds_even_with_all_pass():
    assert rules.decide([("blocker", "PASS", None)], changed_unattributed=1) == "HOLD"


def test_hold_wins_over_abstention():
    assert rules.decide([("blocker", "NOT_RUN", "NOT_RUN"), ("blocker", "FAIL", None)]) == "HOLD"
    assert rules.decide([("blocker", "NOT_RUN", "NOT_RUN")], changed_unattributed=2) == "HOLD"


def test_attributed_changes_alone_do_not_hold():
    assert rules.decide([("blocker", "PASS", None)], changed_unattributed=0) == "RELEASE"


def test_first_abstaining_row_is_the_first_in_order():
    rows = [("A", "blocker", "PASS", None), ("B", "blocker", "NOT_RUN", "PIN_DRIFT"), ("C", "blocker", "NOT_RUN", "NOT_RUN")]
    assert rules.first_abstaining(rows) == rows[1]
    assert rules.first_abstaining(rows[:1]) is None


def test_verdict_rank_orders_outcomes():
    assert [rules.verdict_rank(v) for v in ("RELEASE", "ABSTAINED_NO_DECISION", "HOLD")] == [0, 1, 2]


@pytest.mark.parametrize("reason", ["NOT_RUN", "PIN_DRIFT", "LABELS_UNOBTAINABLE", "OWNER_INPUT_MISSING", "LEAKAGE_UNSTRATIFIED", "SNAPSHOT_UNAPPROVED"])
def test_every_reason_code_has_a_resolution(reason):
    text = rules.resolved_by("S01-A1", reason)
    assert text and "{" not in text


# ---- rows from measurements ---------------------------------------------------------------------------------------------------------------------
def test_no_measurement_is_not_run():
    row = engine.row_for(crit(), None, PINS)
    assert (row.status, row.reason_code, row.measured) == ("NOT_RUN", "NOT_RUN", None)


def test_measurement_on_the_candidate_pins_stands():
    row = engine.row_for(crit(), meas(), PINS)
    assert (row.status, row.measured) == ("PASS", "ok")


def test_measurement_on_other_pins_is_pin_drift():
    row = engine.row_for(crit(), meas(pins={"hpo": "release A (synthetic)"}), PINS)
    assert (row.status, row.reason_code, row.measured) == ("NOT_RUN", "PIN_DRIFT", None)
    assert row.note is not None and "hpo" in row.note


def test_a_measurement_with_no_recorded_pins_cannot_match_pinned_candidate():
    m = Measurement(criterion_id="C-1", status="PASS", measured="ok")
    assert engine.row_for(crit(), m, PINS).reason_code == "PIN_DRIFT"


def test_unpinned_candidate_and_unpinned_measurement_agree():
    m = Measurement(criterion_id="C-1", status="PASS", measured="ok")
    assert engine.row_for(crit(), m, {}).status == "PASS"


@pytest.mark.parametrize(("left", "right", "expected"), [({"a": "1"}, {"a": "1"}, []), ({"a": "1"}, {"a": "2"}, ["a"]), (None, {"a": "1"}, ["a"]),
                                                          ({"a": "1", "b": "2"}, {"a": "1"}, ["b"]), ({}, {}, []), (None, {}, [])])
def test_pin_differences(left, right, expected):
    assert engine.pin_differences(left, right) == expected


def test_a_failing_blocker_gives_hold():
    verdict = engine.evaluate(_registry([crit()]), "R1", "R1-x", PINS, [meas(status="FAIL", measured=0.2)], ZERO)
    assert verdict.verdict == "HOLD" and verdict.message is None


def test_status_the_class_does_not_allow_is_an_error():
    with pytest.raises(MeasurementError):
        engine.row_for(crit(cls="blocker"), meas(status="FALLBACK"), PINS)
    with pytest.raises(MeasurementError):
        engine.row_for(crit(cls="report_only"), meas(status="PASS"), PINS)


def test_unknown_and_duplicate_measurements_are_errors():
    with pytest.raises(MeasurementError):
        engine.assemble_rows([crit()], [meas("NOPE")], PINS)
    with pytest.raises(MeasurementError):
        engine.assemble_rows([crit()], [meas(), meas()], PINS)


def test_measurements_of_other_target_criteria_are_ignored_when_known():
    rows = engine.assemble_rows([crit()], [meas(), meas("R2-ONLY")], PINS, known_ids=["C-1", "R2-ONLY"])
    assert [r.criterion_id for r in rows] == ["C-1"]


def test_a_criterion_with_no_test_takes_no_measurement():
    assert engine.row_for(crit(status="UNSET", test=False), None, PINS).note and "no acceptance test" in engine.row_for(crit(status="UNSET", test=False), None, PINS).note
    with pytest.raises(MeasurementError):
        engine.row_for(crit(status="UNSET", test=False), meas(), PINS)


@pytest.mark.parametrize("status", ["PASS", "FAIL"])
def test_unset_threshold_cannot_be_judged(status):
    row = engine.row_for(crit(status="UNSET"), meas(status=status), PINS)
    assert (row.status, row.reason_code) == ("NOT_RUN", "OWNER_INPUT_MISSING")


def test_unset_threshold_on_a_report_only_row_may_be_reported():
    row = engine.row_for(crit(cls="report_only", status="UNSET"), meas(status="REPORTED"), PINS)
    assert row.status == "REPORTED"


def test_a_not_run_measurement_keeps_its_own_reason():
    row = engine.row_for(crit(), meas(status="NOT_RUN", reason="OWNER_INPUT_MISSING"), PINS)
    assert row.reason_code == "OWNER_INPUT_MISSING"
    assert engine.row_for(crit(), meas(status="NOT_RUN"), PINS).reason_code == "NOT_RUN"


def test_blocked_on_blocked_allowed_still_releases():
    verdict = engine.evaluate(_registry([crit("C-1", cls="blocked_allowed")]), "R1", "R1-x", PINS,
                              [meas(status="BLOCKED", reason="LABELS_UNOBTAINABLE")], ZERO)
    assert verdict.verdict == "RELEASE"


def test_blocked_on_a_blocker_abstains_with_the_exact_message():
    verdict = engine.evaluate(_registry([crit()]), "R1", "R1-x", PINS, [meas(status="BLOCKED", reason="LABELS_UNOBTAINABLE")], ZERO)
    assert verdict.verdict == "ABSTAINED_NO_DECISION"
    assert verdict.message == ("Release not decided: criterion C-1 has no valid measurement on this candidate (LABELS_UNOBTAINABLE). "
                               "No release was declared and the previous release stays current. This is not a test failure.")


def test_fallback_releases_and_report_only_pin_drift_abstains():
    ok = engine.evaluate(_registry([crit("C-1", cls="fail_closed")]), "R1", "R1-x", PINS, [meas(status="FALLBACK")], ZERO)
    assert ok.verdict == "RELEASE"
    drift = engine.evaluate(_registry([crit("C-1", cls="report_only")]), "R1", "R1-x", PINS, [meas(status="REPORTED", pins={"hpo": "old"})], ZERO)
    assert drift.verdict == "ABSTAINED_NO_DECISION"


def test_unattributed_golden_change_beats_a_not_run_row():
    diff = GoldenDiff(identical=1, changed_attributed=0, changed_unattributed=1)
    verdict = engine.evaluate(_registry([crit()]), "R1", "R1-x", PINS, [], diff)
    assert verdict.verdict == "HOLD"
    assert engine.blocking_rows(verdict)[-1][0] == "golden_diff"


def test_blocking_rows_names_each_stopper():
    verdict = engine.evaluate(_registry([crit("A"), crit("B"), crit("C", cls="report_only")]), "R1", "R1-x", PINS, [meas("A", status="FAIL", measured=1)], ZERO)
    assert [cid for cid, _ in engine.blocking_rows(verdict)] == ["A", "B"]


def test_build_verdict_result_validates_again():
    verdict = engine.evaluate(_registry([crit("A"), crit("B")]), "R1", "R1-x", PINS, [meas("A")], ZERO)
    assert GateVerdict.model_validate(json.loads(json.dumps(verdict.model_dump(mode="json", by_alias=True)))) == verdict


def test_gate_refusals():
    assert engine.gate_refusals([], True, {"phenopacket_store": ["0.1.27"]}) == []
    assert engine.gate_refusals(["S01-A1"], False, {}) == []
    assert "threshold changed" in engine.gate_refusals(["S01-A1"], True, {})[0]
    assert "two tags" in engine.gate_refusals([], False, {"phenopacket_store": ["0.1.27", "0.1.26"]})[0]
    assert engine.gate_refusals([], False, {"phenopacket_store": ["0.1.27", "0.1.27"]}) == []


# ---- the real registry through the engine -----------------------------------------------------------------------------------------------------
def test_empty_run_on_the_real_registry_abstains_on_the_first_blocker():
    registry = load_registry()
    verdict = engine.evaluate(registry, "R1", "R1-x", PINS, [], ZERO)
    assert verdict.verdict == "ABSTAINED_NO_DECISION"
    assert verdict.message is not None and "S01-A1" in verdict.message
    assert {r.status for r in verdict.rows} == {"NOT_RUN"}


def test_r2_needs_every_r1_row_and_more():
    registry = load_registry()
    r1, r2 = criteria_for(registry, "R1"), criteria_for(registry, "R2")
    assert {c.criterion_id for c in r1} < {c.criterion_id for c in r2}
    assert all(c in r2 for c in r1)
    with pytest.raises(ValueError):
        criteria_for(registry, "R3")


def _registry(criteria: list[Criterion]) -> RegistryFile:
    return RegistryFile.model_validate({"registry_version": "t", "read_on": "2026-12-23", "note": "invented",
                                        "sources": {"S01": {"file": "S01 - x.md", "sha256": "0" * 64}},
                                        "criteria": [c.model_dump(mode="json", by_alias=True) for c in criteria]})
