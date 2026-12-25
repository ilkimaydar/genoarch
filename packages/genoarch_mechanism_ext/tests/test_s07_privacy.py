"""S07 task 16: retention, purge, the privacy scan and the open questions for counsel (UNVERIFIED: no legal review has been done)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from genoarch_mechanism_ext import counsel_questions, privacy_report, purge_due, retention_plan, scan_bundle
from genoarch_mechanism_ext.s07_privacy import LEGAL_STATUS, StoredRecord, stored_fields_for

NOW = datetime(2026, 12, 25, 12, 0, 0, tzinfo=timezone.utc)


def record(kind, age_days=0, ended=False, rid="r1"):
    return StoredRecord(rid, kind, NOW - timedelta(days=age_days), ended)


@pytest.mark.parametrize(
    "kind, age, ended, due",
    [
        ("class_d_content", 0, False, False),
        ("class_d_content", 0, True, True),
        ("bundle_rows", 0, True, True),
        ("bundle_rows", 40, False, False),
        ("class_d_descriptor", 29, False, False),
        ("class_d_descriptor", 30, False, True),
        ("s07_output", 31, False, True),
        ("provenance_event", 10, True, False),
        ("provenance_event", 45, False, True),
        ("not_a_kind", 0, False, True),
    ],
)
def test_purge_due(kind, age, ended, due):
    assert bool(purge_due([record(kind, age, ended)], NOW)) == due


def test_an_unknown_kind_is_due_and_says_why():
    assert purge_due([record("mystery")], NOW) == [("r1", "unknown kind: not covered by the retention plan")]


def test_purge_does_not_read_the_system_clock():
    assert purge_due([record("s07_output", 31)], NOW + timedelta(days=0)) and not purge_due([record("s07_output", 31)], NOW - timedelta(days=5))


def test_class_d_content_and_bundle_rows_store_nothing():
    assert stored_fields_for("class_d_content") == () and stored_fields_for("bundle_rows") == ()
    assert set(stored_fields_for("class_d_descriptor")) == {"id", "label", "url", "sha256", "pin"}
    assert stored_fields_for("nope") == ()


def test_the_retention_plan_has_no_row_longer_than_thirty_days():
    assert max(rule.max_days or 0 for rule in retention_plan()) == 30


@pytest.mark.parametrize(
    "bundle, klass",
    [
        ({"lanes": [{"rows": [{"bam": "x"}]}]}, "raw_data_key"),
        ({"note": "name" + chr(64) + "example.org"}, "email"),
        ({"calls": ["0/1"]}, "genotype_value"),
        ({"calls": ["1|1"]}, "genotype_value"),
        ({"gt": 1}, "raw_data_key"),
    ],
)
def test_the_scan_finds_the_class_and_never_the_text(bundle, klass):
    found = scan_bundle(bundle)
    assert not found.ok and any(klass in item[1] or item[1] == klass for item in found.findings)
    assert "example.org" not in str(found.findings)


def test_a_clean_bundle_passes():
    assert scan_bundle({"case_id": "SYN-1", "candidates": [{"id": "c1", "gene_symbol": "GENE_A"}]}).ok


def test_the_report_is_marked_unverified_and_owner_only_by_default():
    report = privacy_report({"case_id": "SYN-1"})
    assert report["legal_review"] == LEGAL_STATUS and "UNVERIFIED" in LEGAL_STATUS and report["owner_only"] is True


def test_the_counsel_questions_are_open_and_name_their_source():
    questions = counsel_questions()
    assert [q.question_id for q in questions] == ["Q1", "Q2", "Q3", "Q4", "Q5", "Q6"]
    assert all(q.status == LEGAL_STATUS and q.source for q in questions)


def test_the_report_makes_no_legal_conclusion():
    text = str(privacy_report({"case_id": "SYN-1"})).lower()
    assert "is compliant" not in text and "complies" not in text and "legal advice" not in text
