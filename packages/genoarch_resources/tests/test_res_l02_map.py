"""Tests for the derivation of class, commercial use, status, kind and cost for L02A and L02B rows, and for the overrides file."""

from pathlib import Path

import pytest
from genoarch_resources import CommercialUse, Cost, Kind, LicenceClass, Status
from genoarch_resources.l02_map import OVERRIDES_FILE, Override, derive, load_overrides

OV_HEADER = ["resource_id", "verdict_when_written", "licence_class", "commercial_use", "kind", "status", "cost", "basis"]


def run(dialect="l02a", verdict="OPEN", grade="A", licence="MIT", commercial="YES", hosted="", override=None):
    issues = []
    derived = derive(
        dialect=dialect,
        file="f.tsv",
        row=2,
        rid="X-1",
        verdict=verdict,
        grade=grade,
        licence_text=licence,
        commercial_raw=commercial,
        hosted=hosted,
        override=override,
        issues=issues,
    )
    return derived, issues


def ov(**fields):
    base = dict(resource_id="X-1", verdict_when_written="RESTRICTED", licence_class=None, commercial_use=None, kind=None, status=None, cost=None, basis="b")
    base.update(fields)
    return Override(**base)


@pytest.mark.parametrize(
    "verdict, licence, expected",
    [
        ("OPEN", "CC0 1.0; attribution requested", LicenceClass.OPEN_CC0),
        ("OPEN", "Released into the public domain", LicenceClass.OPEN_CC0),
        ("OPEN", "CC BY 4.0", LicenceClass.OPEN_CC_BY),
        ("OPEN", "Creative Commons Attribution 3.0 for content", LicenceClass.OPEN_CC_BY),
        ("OPEN", "MIT", LicenceClass.OPEN_ATTRIBUTION_OTHER),
        ("OPEN", "CC BY-NC 4.0", LicenceClass.OPEN_ATTRIBUTION_OTHER),
        ("OPEN", "CC BY-SA 3.0", LicenceClass.OPEN_ATTRIBUTION_OTHER),
        ("ATTRIBUTION", "CC BY 4.0 for data", LicenceClass.OPEN_CC_BY),
        ("ATTRIBUTION", "CC0 for most content", LicenceClass.OPEN_ATTRIBUTION_OTHER),
        ("ATTRIBUTION", "Agency terms: credit the source", LicenceClass.OPEN_ATTRIBUTION_OTHER),
        ("SHARE_ALIKE", "ODbL", LicenceClass.OPEN_SHAREALIKE),
        ("UNVERIFIED", "CC BY 4.0", LicenceClass.UNKNOWN),
    ],
)
def test_generic_class_rules(verdict, licence, expected):
    derived, issues = run(verdict=verdict, licence=licence)
    assert derived.licence_class is expected
    assert issues == []


@pytest.mark.parametrize("verdict", ["RESTRICTED", "BLOCKER"])
def test_restricted_and_blocker_without_override_fail_closed_and_report(verdict):
    derived, issues = run(verdict=verdict, licence="CC BY 4.0")
    assert derived.licence_class is LicenceClass.UNKNOWN
    assert any(i.column == "verdict" and "l02_overrides.tsv" in i.message for i in issues)


def test_override_sets_class_and_status_and_cost():
    derived, issues = run(verdict="RESTRICTED", override=ov(licence_class=LicenceClass.NONCOMMERCIAL_ONLY, cost=Cost.FREE_ACADEMIC))
    assert derived.licence_class is LicenceClass.NONCOMMERCIAL_ONLY
    assert derived.cost is Cost.FREE_ACADEMIC
    assert derived.status is Status.RESTRICTED_OWNER_ACTION
    assert issues == []


def test_override_written_for_another_verdict_is_a_drift_error_and_is_ignored():
    derived, issues = run(verdict="OPEN", override=ov(verdict_when_written="RESTRICTED", licence_class=LicenceClass.NONCOMMERCIAL_ONLY))
    assert derived.licence_class is LicenceClass.OPEN_ATTRIBUTION_OTHER
    assert any("re-read the row" in i.message for i in issues)


def test_unknown_verdict_is_reported_and_treated_as_unverified():
    derived, issues = run(verdict="MAYBE")
    assert derived.licence_class is LicenceClass.UNKNOWN
    assert derived.status is Status.CANDIDATE
    assert any("MAYBE" in i.message for i in issues)


@pytest.mark.parametrize(
    "grade, verdict, expected",
    [
        ("A", "OPEN", Status.VERIFIED_OPEN),
        ("A", "ATTRIBUTION", Status.VERIFIED_OPEN),
        ("A", "SHARE_ALIKE", Status.VERIFIED_OPEN),
        ("B", "OPEN", Status.CANDIDATE),
        ("C", "ATTRIBUTION", Status.CANDIDATE),
        ("A", "UNVERIFIED", Status.CANDIDATE),
        ("A", "RESTRICTED", Status.RESTRICTED_OWNER_ACTION),
        ("A", "BLOCKER", Status.RESTRICTED_OWNER_ACTION),
        ("B", "RESTRICTED", Status.CANDIDATE),
    ],
)
def test_l02a_status_from_grade_and_verdict(grade, verdict, expected):
    derived, _ = run(grade=grade, verdict=verdict)
    assert derived.status is expected


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("YES", CommercialUse.YES),
        ("YES: provisional", CommercialUse.YES),
        ("yes: PROVISIONAL", CommercialUse.YES),
        ("NO", CommercialUse.NO),
        ("CONDITIONAL", CommercialUse.NEEDS_LICENCE),
        ("NOT_STATED", CommercialUse.UNKNOWN),
        ("UNKNOWN", CommercialUse.UNKNOWN),
    ],
)
def test_l02a_commercial_use_mapping(raw, expected):
    derived, issues = run(commercial=raw)
    assert derived.commercial_use is expected
    assert issues == []


def test_l02a_unknown_commercial_word_is_reported_and_unknown():
    derived, issues = run(commercial="SOMETIMES")
    assert derived.commercial_use is CommercialUse.UNKNOWN
    assert any(i.column == "commercial_use" for i in issues)


@pytest.mark.parametrize("verdict, expected", [("OPEN", CommercialUse.YES), ("ATTRIBUTION", CommercialUse.YES), ("UNVERIFIED", CommercialUse.UNKNOWN)])
def test_l02b_commercial_use_follows_the_verdict_for_the_mechanical_verdicts(verdict, expected):
    derived, issues = run(dialect="l02b", verdict=verdict, grade=None, commercial="free text")
    assert derived.commercial_use is expected
    assert issues == []


@pytest.mark.parametrize("verdict", ["SHARE_ALIKE", "RESTRICTED", "BLOCKER"])
def test_l02b_other_verdicts_need_an_explicit_commercial_value(verdict):
    derived, issues = run(dialect="l02b", verdict=verdict, grade=None, override=ov(verdict_when_written=verdict, licence_class=LicenceClass.UNKNOWN))
    assert derived.commercial_use is CommercialUse.UNKNOWN
    assert any(i.column == "commercial_use" for i in issues)


def test_l02b_override_commercial_value_is_used():
    derived, issues = run(
        dialect="l02b", verdict="RESTRICTED", grade=None, override=ov(licence_class=LicenceClass.NONCOMMERCIAL_ONLY, commercial_use=CommercialUse.NO)
    )
    assert derived.commercial_use is CommercialUse.NO
    assert issues == []


@pytest.mark.parametrize(
    "hosted, expected", [("hosted web service", Kind.SERVICE), ("Hosted API", Kind.SERVICE), ("self-hosted", Kind.MODEL), ("n/a", Kind.MODEL), ("", Kind.MODEL)]
)
def test_l02b_kind_from_hosting_column(hosted, expected):
    derived, _ = run(dialect="l02b", verdict="OPEN", grade=None, hosted=hosted)
    assert derived.kind is expected


def test_l02a_rows_are_data_and_cost_is_unknown_unless_an_override_says_otherwise():
    derived, _ = run()
    assert derived.kind is Kind.DATA
    assert derived.cost is Cost.UNKNOWN


# overrides file


def write_overrides(tmp_path, rows):
    path = tmp_path / "ov.tsv"
    path.write_text("\n".join("\t".join(r) for r in [OV_HEADER] + rows) + "\n", encoding="utf-8")
    return path


def good_row(**fields):
    base = {
        "resource_id": "X-1",
        "verdict_when_written": "RESTRICTED",
        "licence_class": "UNKNOWN",
        "commercial_use": "",
        "kind": "",
        "status": "",
        "cost": "",
        "basis": "why",
    }
    base.update(fields)
    return [base[c] for c in OV_HEADER]


def test_packaged_overrides_file_loads_without_problems():
    overrides, issues = load_overrides()
    assert issues == []
    assert len(overrides) >= 50
    assert OVERRIDES_FILE.name == "l02_overrides.tsv"
    assert all(o.basis for o in overrides.values())


def test_overrides_file_round_trip(tmp_path):
    overrides, issues = load_overrides(write_overrides(tmp_path, [good_row(licence_class="restricted dua", cost="free academic")]))
    assert issues == []
    assert overrides["X-1"].licence_class is LicenceClass.RESTRICTED_DUA
    assert overrides["X-1"].cost is Cost.FREE_ACADEMIC


@pytest.mark.parametrize(
    "fields, column",
    [
        ({"resource_id": ""}, "resource_id"),
        ({"verdict_when_written": "FINE"}, "verdict_when_written"),
        ({"basis": ""}, "basis"),
        ({"licence_class": "OPEN"}, "licence_class"),
        ({"commercial_use": "MAYBE"}, "commercial_use"),
        ({"kind": "dataset"}, "kind"),
        ({"status": "DONE"}, "status"),
        ({"cost": "CHEAP"}, "cost"),
    ],
)
def test_overrides_negative_cases_name_file_row_and_column(tmp_path, fields, column):
    overrides, issues = load_overrides(write_overrides(tmp_path, [good_row(**fields)]))
    assert overrides == {}
    assert [(i.file, i.row, i.column) for i in issues] == [("ov.tsv", 2, column)]


def test_overrides_duplicate_id_is_reported(tmp_path):
    overrides, issues = load_overrides(write_overrides(tmp_path, [good_row(), good_row()]))
    assert len(overrides) == 1
    assert issues[0].row == 3 and "twice" in issues[0].message


def test_overrides_missing_required_column(tmp_path):
    path = tmp_path / "ov.tsv"
    path.write_text("resource_id\tverdict_when_written\nX-1\tRESTRICTED\n", encoding="utf-8")
    overrides, issues = load_overrides(path)
    assert overrides == {}
    assert [i.column for i in issues] == ["basis"]


def test_overrides_path_argument_accepts_a_path_object(tmp_path):
    assert isinstance(tmp_path, Path)
    assert load_overrides(write_overrides(tmp_path, []))[0] == {}


@pytest.mark.parametrize("content, text", [(b"", "file is empty"), (b"\xff\xfe\x00bad", "not valid UTF-8")])
def test_an_unusable_overrides_file_gives_no_overrides_and_one_issue_naming_the_file(tmp_path, content, text):
    path = tmp_path / "ov.tsv"
    path.write_bytes(content)
    overrides, issues = load_overrides(path)
    assert overrides == {}
    assert [(i.file, i.row, i.column) for i in issues] == [("ov.tsv", 1, "*")]
    assert text in issues[0].message
