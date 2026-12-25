"""The own-source overlap library (task 8): flags, shares, strata, the Mantel-Haenszel contrast, ECE, the record and the D-SL10-4 and D-SL10-2 defaults."""

from __future__ import annotations

import pytest
from genoarch_qa import leakage_gate, leakage_measurement
from genoarch_qa.models import Intervention
from genoarch_release_gate import (
    CaseRow,
    GateSettings,
    IndexRow,
    build_leakage_record,
    declared_from,
    deletion_units,
    ece,
    mantel_haenszel_difference,
    overlap_flags,
    overlap_label,
    quote_decision,
    reference_date,
)
from genoarch_release_gate.overlap import overlap_share, stratum_ece, stratum_rates

from ._helpers import PINS, case_row, example_record, t1_case, toy_cases, toy_record


def test_overlap_flag_is_true_false_or_unknown():
    cases, index = toy_cases()
    flags = overlap_flags(cases + [case_row("U1", "DA", None, "evaluation", True)], index)
    assert flags["A1"] is True and flags["A3"] is False and flags["B1"] is True and flags["U1"] is None
    assert overlap_flags([case_row("X", "NOPE", "S1", "evaluation", True)], index)["X"] is False  # a disease with no index row cites nothing


def test_duplicate_case_ids_are_refused():
    cases, index = toy_cases()
    with pytest.raises(ValueError):
        overlap_flags(cases + [cases[0]], index)


def test_shares_count_unknown_cases_apart():
    cases, index = toy_cases()
    cases = cases + [case_row("U1", "DA", None, "evaluation", True)]
    flags = overlap_flags(cases, index)
    assert overlap_share(cases, flags, "evaluation") == (pytest.approx(3 / 8), 8, 1)
    assert overlap_share(cases, flags, "calibration") == (pytest.approx(0.5), 2, 0)
    assert overlap_share(cases, flags, "nothing")[0] is None


def test_stratum_rates_and_hand_computed_mantel_haenszel_difference():
    cases, index = toy_cases()
    flags = overlap_flags(cases, index)
    over, other, n1, n0 = stratum_rates(cases, flags, "disease top-1")
    assert (over, other, n1, n0) == (pytest.approx(2 / 3), pytest.approx(2 / 5), 3, 5)
    diff, used = mantel_haenszel_difference(cases, flags, "disease top-1")
    assert used == 2 and diff == pytest.approx(1 / 7)  # weights 1 and 0.75, differences 0.5 and -1/3


def test_a_disease_with_one_stratum_is_left_out_and_none_remain_gives_none():
    index = [IndexRow(disease_id="DA", source_ids=("S1",))]
    only_overlap = [case_row("A1", "DA", "S1", "evaluation", True)]
    assert mantel_haenszel_difference(only_overlap, overlap_flags(only_overlap, index), "disease top-1") == (None, 0)
    assert stratum_rates(only_overlap, overlap_flags(only_overlap, index), "disease top-1")[1] is None


def test_ece_matches_a_hand_computed_toy_and_its_edges():
    assert ece([0.1, 0.9], [False, True]) == pytest.approx(0.1)
    assert ece([0.0], [False]) == 0.0 and ece([1.0], [True]) == 0.0
    assert ece([0.5, 0.5], [True, False]) == pytest.approx(0.0)
    assert ece([0.2, 0.2], [True, True], bins=15) == pytest.approx(0.8)  # 0.2 sits in the bin that closes at 3/15
    assert ece([0.7], [False], bins=1) == pytest.approx(0.7)


@pytest.mark.parametrize("conf", [-0.1, 1.1, float("nan"), float("inf"), True, "0.5"])
def test_ece_refuses_bad_confidences(conf):
    with pytest.raises(ValueError):
        ece([conf], [True])


def test_ece_refuses_empty_unequal_and_zero_bins():
    for args in (([], []), ([0.5], [True, False])):
        with pytest.raises(ValueError):
            ece(*args)
    with pytest.raises(ValueError):
        ece([0.5], [True], bins=0)


def test_stratum_ece_none_when_a_stratum_has_no_confidence():
    cases, index = toy_cases()
    flags = overlap_flags(cases, index)
    assert all(v is not None for v in stratum_ece(cases, flags))
    no_conf = [case_row(c.case_id, c.disease_id, c.source_id, c.slice, c.hits["disease top-1"], None) for c in cases]
    assert stratum_ece(no_conf, overlap_flags(no_conf, index)) == (None, None)


def test_deletion_units_are_distinct_disease_source_pairs():
    cases, index = toy_cases()
    assert deletion_units(cases, overlap_flags(cases, index)) == [("DA", "S1"), ("DA", "S2"), ("DB", "S3")]


def test_a_complete_record_has_the_label_and_passes_the_gate():
    record = toy_record()
    assert record.guard_result.status == "PASS_WITH_LABEL" and not record.missing_items()
    assert record.own_source_overlap.evaluation_share == pytest.approx(3 / 8) and record.own_source_overlap.calibration_share == pytest.approx(0.5)
    assert record.shift_check.overlap_share_difference == pytest.approx(-0.125) and record.shift_check.tolerated_shift.startswith("UNSET")
    assert [m.metric for m in record.stratified_metrics] == ["disease top-1", "ECE"]
    assert record.stratified_metrics[0].within_disease_difference == pytest.approx(1 / 7)
    assert leakage_gate([t1_case()], [record]).status == "PASS"
    assert leakage_measurement([t1_case()], [record]).status == "PASS"


def test_the_label_equals_the_one_in_the_sibling_guard_text():
    record = toy_record()
    label = overlap_label("latest-release", record.own_source_overlap.evaluation_share)
    assert label == "latest-release, 37.5% own-source overlap" and f"'{label}'" in record.guard_result.may_publish
    assert overlap_label("as-of", 0.795) == "as-of, 79.5% own-source overlap" and overlap_label("as-of", 0.8) == "as-of, 80% own-source overlap"


def test_an_intervention_that_reported_allows_an_accuracy_claim():
    record = toy_record(Intervention(kind="own_source_deletion", planned=[]))
    assert record.guard_result.status == "PASS" and record.guard_result.accuracy_claim_allowed is True
    assert leakage_gate([t1_case("SYN-A", use="accuracy", leakage_record_id="TOY-001")], [record]).status == "PASS"
    assert leakage_gate([t1_case("SYN-A", use="accuracy", leakage_record_id="TOY-001")], [toy_record()]).status == "FAIL"


def test_a_missing_stratum_leaves_the_record_unstratified():
    cases, index = toy_cases()
    only_overlap = [c for c in cases if overlap_flags(cases, index)[c.case_id] is not False]
    record = build_leakage_record("TOY-002", declared_from(PINS, "disease", "latest-release", "per case"), only_overlap, index, ["disease top-1"])
    assert record.guard_result.status == "LEAKAGE_UNSTRATIFIED" and "3 stratified metrics" in record.missing_items()
    measurement = leakage_measurement([t1_case()], [record])
    assert measurement.status == "NOT_RUN" and measurement.reason_code == "LEAKAGE_UNSTRATIFIED"


def test_a_missing_slice_or_missing_declaration_is_unstratified_not_invented():
    cases, index = toy_cases()
    no_cal = [c for c in cases if c.slice == "evaluation"]
    record = build_leakage_record("TOY-003", declared_from(PINS, "disease", "latest-release", "per case"), no_cal, index, ["disease top-1"])
    assert record.own_source_overlap is None and "2 own-source overlap" in record.missing_items() and record.shift_check is None
    bare = build_leakage_record("TOY-004", declared_from({}, None, None, None), cases, index, ["disease top-1"])
    assert bare.guard_result.status == "LEAKAGE_UNSTRATIFIED" and "1 split unit" in bare.missing_items() and "1 pins" in bare.missing_items()


def test_the_example_record_matches_the_worked_example_numbers():
    record = example_record()
    assert record.guard_result.status == "PASS_WITH_LABEL"
    assert round(record.own_source_overlap.evaluation_share, 3) == 0.467 and round(record.own_source_overlap.calibration_share, 3) == 0.25


# ---------------------------------------------------------------------------------------------- D-SL10-4 and D-SL10-2 (DEFAULT_ASSUMED)
def test_quote_decision_default_allows_only_with_the_label_and_the_other_value_blocks():
    record = toy_record()
    allowed = quote_decision(record)
    assert (
        allowed.allowed
        and allowed.label == "latest-release, 37.5% own-source overlap"
        and allowed.label_status == "DEFAULT_ASSUMED"
        and allowed.decision_id == "D-SL10-4"
    )
    blocked = quote_decision(record, GateSettings(accuracy_before_e0b="block"))
    assert not blocked.allowed and blocked.label is None


def test_quote_decision_after_an_intervention_and_for_an_unstratified_record():
    done = quote_decision(toy_record(Intervention(kind="as_of_rerun", planned=[])))
    assert done.allowed and done.label is None and "strata" in done.reason
    cases, index = toy_cases()
    bare = build_leakage_record("TOY-005", declared_from({}, None, None, None), cases, index, [])
    refused = quote_decision(bare)
    assert not refused.allowed and refused.reason.startswith("the record lacks")


def test_reference_date_rules_and_their_refusals():
    dates = {"a": "2020-05-01", "b": "2019-12-31", "print_date": "2021-01-01", "first_release": "2022-02-02"}
    assert reference_date(dates) == "2019-12-31"
    assert reference_date(dates, GateSettings(reference_date_rule="print_date")) == "2021-01-01"
    assert reference_date(dates, GateSettings(reference_date_rule="first_release")) == "2022-02-02"
    with pytest.raises(ValueError):
        reference_date({}, DEFAULT_SETTINGS_FOR_TEST)
    with pytest.raises(ValueError):
        reference_date({"a": "2020-01-01"}, GateSettings(reference_date_rule="print_date"))


@pytest.mark.parametrize("bad", ["", "2019", "2019-3-4", "2019-13-01", "2019-02-30", "March 2019", "take 5 mg daily", None, 20190304])
def test_reference_date_refuses_a_value_that_is_not_a_calendar_day(bad):
    # VER20-59-2: min() over the raw strings returned "" or a bare year ahead of a real date.
    with pytest.raises(ValueError) as caught:
        reference_date({"pubmed_a": bad, "pubmed_b": "2020-01-01"})
    assert "take 5 mg" not in str(caught.value)
    with pytest.raises(ValueError):
        reference_date({"print_date": bad}, GateSettings(reference_date_rule="print_date"))


DEFAULT_SETTINGS_FOR_TEST = GateSettings()


def test_the_declared_reference_date_text_follows_the_setting():
    one = declared_from(PINS, "disease", "latest-release", "per case")
    other = declared_from(PINS, "disease", "latest-release", "per case", GateSettings(reference_date_rule="print_date"))
    assert one.reference_date_rule == "earliest of four PubMed date fields" and other.reference_date_rule == "print date"


def test_case_rows_reject_unknown_fields_and_bad_slices():
    with pytest.raises(ValueError):
        CaseRow(case_id="X", disease_id="D", slice="test", hits={"m": True})  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        CaseRow.model_validate({"case_id": "X", "disease_id": "D", "slice": "evaluation", "hits": {}, "email": "x"})
