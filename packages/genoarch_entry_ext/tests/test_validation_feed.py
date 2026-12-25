"""SX1-23 / OD-063: gate rows and leakage records to card inputs."""

import json

import pytest
from genoarch_entry_ext import validation_feed as V
from genoarch_qa import GateRow, LeakageRecord
from genoarch_report.cards import NOT_MEASURED, build_card, parse_card_inputs

from ._data import PACKAGES

BASE = parse_card_inputs(json.loads((PACKAGES / "genoarch_report" / "examples" / "card_inputs.synthetic.json").read_text(encoding="utf-8")))
LEAK = {
    "record_id": "SYNTH-EVAL-901",
    "declared": {
        "pins": {"hpo": "release B (synthetic)"},
        "split_unit_made_disjoint": "disease",
        "reference_date_rule": "earliest of four PubMed date fields",
        "label_type": "latest-release",
        "date_granularity": "per case",
    },
    "own_source_overlap": {
        "definition": "the case's source publication is cited in index rows of its own disease",
        "calibration_share": 0.5,
        "evaluation_share": 0.7,
    },
    "stratified_metrics": [
        {"metric": "disease top-1", "overlap": 0.6, "no_overlap": 0.3, "within_disease_difference": 0.25},
        {"metric": "ECE", "overlap": 0.15, "no_overlap": 0.1},
    ],
    "shift_check": {"overlap_share_difference": 0.2, "tolerated_shift": "UNSET: first baseline needed", "per_stratum_ece_reported": True},
    "intervention": {"kind": "none yet", "planned": ["own-source deletion rerun"]},
    "guard_result": {
        "status": "PASS_WITH_LABEL",
        "may_publish": "numbers only as 'latest-release, 70% own-source overlap' beside each headline number",
        "accuracy_claim_allowed": False,
        "golden_cases_use": "regression_only",
    },
}


def gate(cid, measured, status="REPORTED", reason=None):
    return GateRow.model_validate(
        {
            "criterion_id": cid,
            "class": "report_only",
            "measured": measured,
            "threshold_ref": {"spec": "S01", "section": "8", "text": "synthetic threshold text"},
            "status": status,
            "reason_code": reason,
        }
    )


NOTES = {
    "SYN1-A1": V.Annotation("SYN1", "top-1 rate", "headline", "latest_release", "SET-SYN-A", "2026-12-01", "LR-1"),
    "SYN1-A1S": V.Annotation("SYN1", "top-1 rate", "strict", "latest_release", "SET-SYN-A", "2026-12-01", "LR-1"),
}
RECORDS = {"LR-1": LeakageRecord.model_validate(LEAK)}
UNITS = {"LR-1": "case"}


def card_text(rows, notes=NOTES):
    inputs, feed = V.card_inputs_from_qa(BASE, rows, notes, RECORDS, UNITS)
    return build_card("SYN1", inputs), feed


def test_a_headline_prints_beside_its_strict_sibling_with_the_overlap_label():
    result, feed = card_text([gate("SYN1-A1", 0.5), gate("SYN1-A1S", 0.2)])
    assert feed.labels == ("DEFAULT_ASSUMED OD-063",) and feed.unannotated == () and feed.non_numeric == ()
    text = result.card.text
    assert "0.50" in text and "0.20" in text and "70% own-source overlap" in text


def test_a_headline_without_its_strict_row_is_withheld_not_printed():
    result, _ = card_text([gate("SYN1-A1", 0.5)])
    assert "0.50" not in result.card.text


def test_an_unannotated_row_is_listed_and_makes_no_figure():
    _, feed = card_text([gate("SYN1-A1", 0.5), gate("SYN1-A1S", 0.2), gate("SYN1-ZZ", 0.9)])
    assert feed.unannotated == ("SYN1-ZZ",) and [r.criterion_id for r in feed.rows] == ["SYN1-A1", "SYN1-A1S"]


def test_an_unmeasured_row_keeps_its_reason_and_reads_not_measured():
    result, feed = card_text([gate("SYN1-A1", None, "NOT_RUN", "NOT_RUN"), gate("SYN1-A1S", None, "NOT_RUN", "NOT_RUN")])
    assert feed.rows[0].value is None and feed.rows[0].reason_code == "NOT_RUN" and NOT_MEASURED in result.card.text


def test_a_text_measured_value_is_not_a_figure():
    _, feed = card_text([gate("SYN1-A1", "see note"), gate("SYN1-A1S", 0.2)])
    assert feed.non_numeric == ("SYN1-A1",) and feed.rows[0].value is None


def test_another_leakage_record_changes_the_printed_overlap():
    guard = dict(LEAK["guard_result"], may_publish="numbers only as 'latest-release, 30% own-source overlap' beside each headline number")
    other = dict(LEAK, own_source_overlap=dict(LEAK["own_source_overlap"], calibration_share=0.1, evaluation_share=0.3), guard_result=guard)
    inputs, _ = V.card_inputs_from_qa(BASE, [gate("SYN1-A1", 0.5), gate("SYN1-A1S", 0.2)], NOTES, {"LR-1": LeakageRecord.model_validate(other)}, UNITS)
    assert "30% own-source overlap" in build_card("SYN1", inputs).card.text


def test_a_bad_kind_and_a_missing_unit_are_refused():
    with pytest.raises(ValueError):
        V.figure_rows_from_gate([gate("SYN1-A1", 0.5)], {"SYN1-A1": V.Annotation("SYN1", "m", "median", "latest_release")})
    with pytest.raises(KeyError):
        V.leakage_summaries(RECORDS, {})
