"""Tests for the loaders: the dataset-register layout, L02A, L02B, tolerance and validation errors that name file, row and column."""

import hashlib
import tempfile
from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest
from genoarch_resources import (
    CommercialUse,
    Cost,
    Kind,
    LicenceClass,
    LoadResult,
    ReachableVia,
    SourceInfo,
    Status,
    Tri,
    ValidationIssue,
    load_file,
)
from genoarch_resources.l02_map import Override
from genoarch_resources.loaders import DIALECT_L02A, DIALECT_L02B, DIALECT_REGISTER, detect_dialect, first_url, parse_iso_date, parse_pins
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

CREDENTIAL_URL = "https://" + "user:pw" + "@" + "example.org/x"  # a URL with embedded credentials, built from fragments
EMAIL = "someone" + "@" + "example" + ".org"  # built from fragments so that no scanner matches this file
DIGEST = hashlib.sha256(b"x").hexdigest()


def errors(result):
    return [i for i in result.issues if i.severity == "error"]


def where(issue):
    return (issue.file, issue.row, issue.column)


# result records


def test_a_load_result_holds_rows_issues_and_the_source(tmp_path, ds_table):
    path = ds_table.write(tmp_path / "r.tsv", [ds_table.row(), ds_table.row(dataset_id="T-002", cost="CHEAP")])
    result = load_file(path)
    assert isinstance(result, LoadResult) and isinstance(result.source, SourceInfo)
    assert [r.id for r in result.resources] == ["T-001"] and len(result.issues) == 1
    assert result.source == SourceInfo(file="r.tsv", sha256=hashlib.sha256(path.read_bytes()).hexdigest(), dialect=DIALECT_REGISTER, rows=1)
    with pytest.raises(FrozenInstanceError):
        result.source.rows = 2  # type: ignore[misc]


def test_an_empty_load_result_has_nothing_and_no_source_and_shares_no_lists():
    first, second = LoadResult(), LoadResult()
    assert (first.resources, first.issues, first.source) == ([], [], None)
    first.issues.append(ValidationIssue("a.tsv", 2, "cost", "bad"))
    assert second.issues == []


def test_a_validation_issue_prints_file_row_column_severity_and_message():
    issue = ValidationIssue("a.tsv", 3, "cost", "must be FREE or PAID")
    assert str(issue) == "a.tsv:3:cost: error: must be FREE or PAID"
    assert str(ValidationIssue("a.tsv", 1, "*", "odd", "warning")) == "a.tsv:1:*: warning: odd"
    with pytest.raises(FrozenInstanceError):
        issue.row = 4  # type: ignore[misc]


@pytest.mark.parametrize("content, text", [(b"", "file is empty"), (b"\xff\xfe\x00bad", "not valid UTF-8")])
def test_an_unusable_file_gives_one_issue_no_rows_and_no_source(tmp_path, content, text):
    path = tmp_path / "bad.tsv"
    path.write_bytes(content)
    result = load_file(path)
    assert result.resources == [] and result.source is None
    assert [(i.file, i.row, i.column) for i in result.issues] == [("bad.tsv", 1, "*")]
    assert text in result.issues[0].message


# helpers for parsing


@pytest.mark.parametrize(
    "cell, expected",
    [
        ("https://example.org/x", "https://example.org/x"),
        ("https://example.org/x (terms page)", "https://example.org/x"),
        ("see https://example.org/x ; https://example.net/y", "https://example.org/x"),
        ("https://example.org/x.", "https://example.org/x"),
        ("(https://example.org/x)", "https://example.org/x"),
        ("https://example.org/f_(1)", "https://example.org/f_(1)"),
        ("no url here", None),
        ("", None),
    ],
)
def test_first_url(cell, expected):
    assert first_url(cell) == expected


@pytest.mark.parametrize("raw", ["2026-1-5", "20261223", "2026-12-23T00:00", "23/12/2026", "", "2026-13-01"])
def test_parse_iso_date_rejects_other_forms(raw):
    with pytest.raises(ValueError):
        parse_iso_date(raw)


def test_parse_iso_date_accepts_the_one_form():
    assert parse_iso_date("2026-12-23").isoformat() == "2026-12-23"


def test_parse_pins_reads_entries_and_ignores_empty_ones():
    pins = parse_pins(f"a.tsv|{DIGEST}|10 ; b/c.json|{DIGEST.upper()}|0".replace(f"|{DIGEST.upper()}|0", f"|{hashlib.sha256(b'').hexdigest()}|0") + ";")
    assert [(p.path, p.size) for p in pins] == [("a.tsv", 10), ("b/c.json", 0)]


@pytest.mark.parametrize(
    "raw",
    [
        "a.tsv",
        f"a.tsv|{DIGEST}",
        f"a.tsv|{DIGEST}|ten",
        f"a.tsv|{DIGEST}|-1",
        "a.tsv|nothex|1",
        f"/abs|{DIGEST}|1",
        f"a.tsv|{DIGEST}|1|https://example.org/a|extra",
        f"a.tsv|{DIGEST}|1|",
        f"a.tsv|{DIGEST}|1|ftp://example.org/a.tsv",
        f"a.tsv|{DIGEST}|1|https://example.org/a b",
        f"a.tsv|{DIGEST}|1|{CREDENTIAL_URL}",
        f"a.tsv|{DIGEST}|1|not a url",
    ],
)
def test_parse_pins_rejects_malformed_entries(raw):
    with pytest.raises(ValueError):
        parse_pins(raw)


def test_parse_pins_reads_an_optional_download_url():
    pins = parse_pins(f"a.tsv|{DIGEST}|1|https://example.org/files/a.tsv; b.tsv|{DIGEST}|2")
    assert [p.url for p in pins] == ["https://example.org/files/a.tsv", None]


@pytest.mark.parametrize("url", ["https://example.org/a.tsv?sig=SYNTHETIC_SECRET", "https://example.org/a.tsv#part", "https://example.org/a.tsv?x=1"])
def test_parse_pins_refuses_a_url_with_a_query_string_or_fragment_without_repeating_it(url):
    with pytest.raises(ValueError, match="query string or fragment") as info:
        parse_pins(f"a.tsv|{DIGEST}|1|{url}")
    assert "SYNTHETIC_SECRET" not in str(info.value)


def test_detect_dialect():
    assert detect_dialect(["id", "licence_or_terms", "verdict"]) == DIALECT_L02A
    assert detect_dialect(["id", "licence_name", "verdict"]) == DIALECT_L02B
    assert detect_dialect(["dataset_id", "name", "licence"]) == DIALECT_REGISTER
    assert detect_dialect(["licence_or_terms"]) == DIALECT_REGISTER


# dataset-register layout


def test_example_register_loads_cleanly(example_path):
    result = load_file(example_path)
    assert result.issues == []
    assert len(result.resources) == 10
    assert result.source.dialect == DIALECT_REGISTER and result.source.rows == 10
    first = result.resources[0]
    assert first.id == "SYN-001" and first.series == "syn-freq" and first.release_date.isoformat() == "2024-01-15"
    assert first.licence_class is LicenceClass.OPEN_CC0 and first.cost is Cost.FREE and first.status is Status.VERIFIED_OPEN
    assert first.pins[0].path == "freq.tsv"
    assert first.extra == {"team_note": "first release"}
    assert first.source_file == "SYNTHETIC_register_10.tsv" and first.source_row == 2


def test_placeholder_urls_become_none_without_complaint(tmp_path, ds_table):
    path = ds_table.write(tmp_path / "r.tsv", [ds_table.row(landing_url="not located", licence_evidence_url="not recorded", status="CANDIDATE")])
    result = load_file(path)
    assert result.issues == []
    assert result.resources[0].landing_url is None and result.resources[0].evidence_url is None


@pytest.mark.parametrize(
    "cell",
    [
        "see the website",
        "ftp://example.org/x",
        CREDENTIAL_URL,
        "https://example.org/a b",
        "10.5281/zenodo.123",
        "e.g. the licence page",
        "example.org/x ftp://example.net/y",
        "user:pw" + "@" + "example.org/x",
    ],
)
def test_other_text_in_a_url_column_is_an_error_naming_the_column(tmp_path, ds_table, cell):
    path = ds_table.write(tmp_path / "r.tsv", [ds_table.row(landing_url=cell)])
    result = load_file(path)
    assert {where(i) for i in errors(result)} == {("r.tsv", 2, "landing_url")}
    assert result.resources == []


BARE_HOST_CELLS = [
    "example.org/clinmave (as written in the paper)",
    "example.org",
    "example.org/a/b",
    "sub.example.org:8080/x some note",
    "EXAMPLE.ORG/Data (as written)",
]


@pytest.mark.parametrize("column, field", [("landing_url", "landing_url"), ("licence_evidence_url", "evidence_url")])
@pytest.mark.parametrize("cell", BARE_HOST_CELLS)
def test_a_bare_host_gives_no_url_a_warning_and_the_text_in_extra(tmp_path, ds_table, column, field, cell):
    path = ds_table.write(tmp_path / "r.tsv", [ds_table.row(**{column: cell, "status": "CANDIDATE"})])
    result = load_file(path)
    assert errors(result) == []
    assert [(i.severity, i.column) for i in result.issues] == [("warning", column)]
    resource = result.resources[0]
    assert getattr(resource, field) is None
    assert resource.extra[f"{column} (as written)"] == cell


def test_the_warning_for_a_bare_host_names_file_row_and_column(tmp_path, ds_table):
    path = ds_table.write(tmp_path / "r.tsv", [ds_table.row(), ds_table.row(dataset_id="T-002", landing_url="example.org/x (as written)", status="CANDIDATE")])
    (issue,) = load_file(path).issues
    assert str(issue).startswith("r.tsv:3:landing_url: warning: ")
    assert "no URL was recorded" in str(issue)


def test_a_verified_row_whose_evidence_is_a_bare_host_also_warns_that_no_evidence_url_is_recorded(tmp_path, ds_table):
    path = ds_table.write(tmp_path / "r.tsv", [ds_table.row(licence_evidence_url="example.org/licence")])
    result = load_file(path)
    assert errors(result) == [] and len(result.resources) == 1
    assert len(result.issues) == 2
    assert any("no evidence URL is recorded" in i.message for i in result.issues)
    assert any("no URL was recorded" in i.message for i in result.issues)


def test_a_bare_host_in_an_l02_evidence_column_is_kept_as_written(tmp_path, l02a_table):
    row = l02a_table.row(primary_url="example.org/terms (as read)")
    result = load_file(l02a_table.write(tmp_path / "a.tsv", [row]))
    assert errors(result) == []
    resource = result.resources[0]
    assert resource.evidence_url is None
    assert resource.extra["primary_url (as written)"] == "example.org/terms (as read)"
    assert [i.column for i in result.issues if "no URL was recorded" in i.message] == ["primary_url"]


def test_an_as_written_key_cannot_clash_with_a_column_name(tmp_path, ds_table):
    header = list(ds_table.header) + ["landing_url_as_written"]
    row = ds_table.row(landing_url="example.org/x (note)", status="CANDIDATE") + ["a real column"]
    result = load_file(ds_table.write(tmp_path / "r.tsv", [row], header=header))
    assert result.resources[0].extra == {"landing_url_as_written": "a real column", "landing_url (as written)": "example.org/x (note)"}


@settings(max_examples=60, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(
    labels=st.lists(st.from_regex(r"[a-z][a-z0-9]{0,8}", fullmatch=True), min_size=1, max_size=3),
    tld=st.sampled_from(["org", "com", "net", "edu", "cn"]),
    path=st.sampled_from(["", "/", "/a", "/a/b_c"]),
    note=st.sampled_from(["", " (as written in the paper)", " see the paper"]),
)
def test_property_a_cell_that_starts_with_a_bare_host_never_becomes_a_url(ds_table, labels, tld, path, note):
    cell = ".".join(labels + [tld]) + path + note
    with tempfile.TemporaryDirectory() as folder:
        result = load_file(ds_table.write(Path(folder) / "r.tsv", [ds_table.row(landing_url=cell, status="CANDIDATE")]))
    assert errors(result) == []
    assert result.resources[0].landing_url is None
    assert result.resources[0].extra["landing_url (as written)"] == cell


@settings(max_examples=150, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(cell=st.text(alphabet=st.characters(min_codepoint=32, max_codepoint=126), max_size=60))
def test_property_a_url_cell_is_never_changed_into_another_url(ds_table, cell):
    with tempfile.TemporaryDirectory() as folder:
        result = load_file(ds_table.write(Path(folder) / "r.tsv", [ds_table.row(landing_url=cell, status="CANDIDATE")]))
    for resource in result.resources:
        assert resource.landing_url in (None, cell.strip())
        if resource.landing_url is not None:
            assert resource.landing_url.startswith(("http://", "https://"))


@pytest.mark.parametrize(
    "field, value",
    [
        ("licence_class", "OPEN"),
        ("cost", "CHEAP"),
        ("commercial_use", "MAYBE"),
        ("status", "DONE"),
        ("reachable_from_shell", "SOMETIMES"),
        ("dated_releases", "SOON"),
        ("verified_on", "23/12/2026"),
    ],
)
def test_invalid_cells_are_reported_with_file_row_and_column(tmp_path, ds_table, field, value):
    path = ds_table.write(tmp_path / "r.tsv", [ds_table.row(), ds_table.row(dataset_id="T-002", **{field: value})])
    result = load_file(path)
    assert [where(i) for i in errors(result)] == [("r.tsv", 3, field)]
    assert [r.id for r in result.resources] == ["T-001"]


@pytest.mark.parametrize("field", ["licence", "licence_class", "cost", "commercial_use", "status"])
def test_blank_required_cells_are_errors(tmp_path, ds_table, field):
    path = ds_table.write(tmp_path / "r.tsv", [ds_table.row(**{field: ""})])
    result = load_file(path)
    assert [where(i) for i in errors(result)] == [("r.tsv", 2, field)]


@pytest.mark.parametrize("field, label", [("dataset_id", "id"), ("name", "name")])
def test_blank_id_or_name_is_an_error(tmp_path, ds_table, field, label):
    path = ds_table.write(tmp_path / "r.tsv", [ds_table.row(**{field: ""})])
    result = load_file(path)
    assert errors(result)[0].column == field and "must not be empty" in errors(result)[0].message
    assert label in errors(result)[0].message or field in errors(result)[0].message


def test_missing_id_column_makes_the_file_unusable(tmp_path):
    path = tmp_path / "r.tsv"
    path.write_text("name\tlicence\nx\ty\n", encoding="utf-8")
    result = load_file(path)
    assert result.resources == [] and result.source is None
    assert errors(result)[0].column == "id" and "dataset_id" in errors(result)[0].message


def test_missing_required_column_is_reported_once_and_rows_fail_closed(tmp_path):
    path = tmp_path / "r.tsv"
    path.write_text("dataset_id\tname\tlicence\nA-1\tSet\tMIT\n", encoding="utf-8")
    result = load_file(path)
    assert {i.column for i in errors(result)} == {"licence_class", "cost", "commercial_use", "status"}
    assert all(i.row == 1 for i in errors(result))
    row = result.resources[0]
    assert row.licence_class is LicenceClass.UNKNOWN and row.cost is Cost.UNKNOWN and row.status is Status.CANDIDATE


def test_synonyms_and_unknown_columns(tmp_path):
    path = tmp_path / "r.tsv"
    path.write_text(
        "ID\tName\tLicense\tLicense Class\tCost\tCommercial\tStatus\tColour\tRelease Date\n"
        "A-1\tSet\tMIT\tOPEN_ATTRIBUTION_OTHER\tFREE\tYES\tVERIFIED_OPEN\tred\t2025-01-02\n",
        encoding="utf-8",
    )
    result = load_file(path)
    assert errors(result) == []
    row = result.resources[0]
    assert row.licence == "MIT" and row.commercial_use is CommercialUse.YES
    assert row.release_date.isoformat() == "2025-01-02"
    assert row.extra == {"colour": "red"}


def test_spelling_variants_of_enumerations_are_accepted(tmp_path, ds_table):
    path = ds_table.write(tmp_path / "r.tsv", [ds_table.row(licence_class="Non-commercial only", cost="free registration", status="verified open")])
    row = load_file(path).resources[0]
    assert row.licence_class is LicenceClass.NONCOMMERCIAL_ONLY and row.cost is Cost.FREE_REGISTRATION and row.status is Status.VERIFIED_OPEN


@pytest.mark.parametrize(
    "cell, expected",
    [
        ("API+COLAB", (ReachableVia.API, ReachableVia.COLAB)),
        ("HF_HUB, COLAB", (ReachableVia.HF_HUB, ReachableVia.COLAB)),
        ("COLAB+COLAB", (ReachableVia.COLAB,)),
        ("none", (ReachableVia.NONE,)),
        ("", ()),
    ],
)
def test_reachable_via_accepts_several_values(tmp_path, ds_table, cell, expected):
    result = load_file(ds_table.write(tmp_path / "r.tsv", [ds_table.row(reachable_via=cell)]))
    assert errors(result) == [] and result.resources[0].reachable_via == expected


def test_reachable_via_names_the_bad_token(tmp_path, ds_table):
    result = load_file(ds_table.write(tmp_path / "r.tsv", [ds_table.row(reachable_via="API+FAX")]))
    assert [where(i) for i in errors(result)] == [("r.tsv", 2, "reachable_via")]
    assert "FAX" in errors(result)[0].message


def test_reachable_from_shell_untested_and_blank(tmp_path, ds_table):
    result = load_file(
        ds_table.write(tmp_path / "r.tsv", [ds_table.row(reachable_from_shell="UNTESTED"), ds_table.row(dataset_id="T-2", reachable_from_shell="")])
    )
    assert [r.reachable_from_shell for r in result.resources] == [Tri.UNTESTED, None]


def test_kind_column(tmp_path, ds_table):
    header = ds_table.header + ["kind"]
    rows = [ds_table.row() + ["service"], ds_table.row(dataset_id="T-2") + [""], ds_table.row(dataset_id="T-3") + ["thing"]]
    result = load_file(ds_table.write(tmp_path / "r.tsv", rows, header=header))
    assert [r.kind for r in result.resources] == [Kind.SERVICE, Kind.DATA]  # the row with an invalid kind is reported and left out
    assert [where(i) for i in errors(result)] == [("r.tsv", 4, "kind")]


def test_pins_column_and_its_errors(tmp_path, ds_table):
    header = ds_table.header + ["pins"]
    rows = [
        ds_table.row() + [f"a.tsv|{DIGEST}|1"],
        ds_table.row(dataset_id="T-2") + ["a.tsv|short|1"],
        ds_table.row(dataset_id="T-3") + [f"a.tsv|{DIGEST}|1;a.tsv|{DIGEST}|1"],
    ]
    result = load_file(ds_table.write(tmp_path / "r.tsv", rows, header=header))
    assert [r.id for r in result.resources] == ["T-001"]
    assert [where(i) for i in errors(result)] == [("r.tsv", 3, "pins"), ("r.tsv", 4, "pins")]


def test_duplicate_id_in_one_file_names_the_first_row(tmp_path, ds_table):
    result = load_file(ds_table.write(tmp_path / "r.tsv", [ds_table.row(), ds_table.row()]))
    assert [r.id for r in result.resources] == ["T-001"]
    assert [where(i) for i in errors(result)] == [("r.tsv", 3, "id")]
    assert "row 2" in errors(result)[0].message


def test_short_row_is_skipped_and_reported(tmp_path, ds_table):
    path = ds_table.write(tmp_path / "r.tsv", [ds_table.row(), ["T-002", "short"]])
    result = load_file(path)
    assert len(result.resources) == 1
    assert [where(i) for i in errors(result)] == [("r.tsv", 3, "*")]


def test_bom_and_crlf_files_load(tmp_path, ds_table):
    path = tmp_path / "r.tsv"
    ds_table.write(path, [ds_table.row()], newline="\r\n")
    path.write_bytes(b"\xef\xbb\xbf" + path.read_bytes())
    result = load_file(path)
    assert result.issues == [] and len(result.resources) == 1


def test_personal_identifier_in_a_cell_is_an_error_that_names_the_class_not_the_string(tmp_path, ds_table):
    path = ds_table.write(tmp_path / "r.tsv", [ds_table.row(evidence_note=f"contact {EMAIL} for terms")])
    result = load_file(path)
    assert result.resources == []
    issue = errors(result)[0]
    assert (issue.file, issue.row, issue.column) == ("r.tsv", 2, "evidence_note")
    assert "email address" in issue.message
    assert EMAIL not in issue.message and "example" not in issue.message


@pytest.mark.parametrize(
    "fields, column",
    [
        ({"status": "VERIFIED_OPEN", "licence_class": "UNKNOWN"}, "licence_class"),
        ({"status": "VERIFIED_OPEN", "licence_evidence_url": "not located"}, "licence_evidence_url"),
        ({"status": "VERIFIED_OPEN", "verified_on": ""}, "verified_on"),
    ],
)
def test_inconsistent_verified_rows_give_warnings_not_errors(tmp_path, ds_table, fields, column):
    result = load_file(ds_table.write(tmp_path / "r.tsv", [ds_table.row(**fields)]))
    assert errors(result) == []
    assert [(i.severity, i.column) for i in result.issues] == [("warning", column)]
    assert len(result.resources) == 1


def test_optional_columns_may_be_absent(tmp_path):
    path = tmp_path / "r.tsv"
    path.write_text(
        "dataset_id\tname\tlicence\tlicence_class\tcost\tcommercial_use\tstatus\nA-1\tSet\tMIT\tOPEN_ATTRIBUTION_OTHER\tFREE\tYES\tCANDIDATE\n",
        encoding="utf-8",
    )
    result = load_file(path)
    assert result.issues == []
    assert result.resources[0].reachable_via == () and result.resources[0].dated_releases is None


# L02A and L02B layouts


def test_l02a_rows_map_onto_resources(tmp_path, l02a_table):
    row = l02a_table.row(
        id="L02A-90",
        primary_url="https://example.org/a (terms) ; https://example.org/b",
        derived_data_obligation="ATTRIBUTION: requested",
        commercial_use="YES: provisional",
        quote_max14words="a short quote",
    )
    result = load_file(l02a_table.write(tmp_path / "a.tsv", [row]))
    assert result.issues == [] and result.source.dialect == DIALECT_L02A
    res = result.resources[0]
    assert res.name == "SYNTHETIC data set" and res.component == "files" and res.kind is Kind.DATA
    assert res.evidence_url == "https://example.org/a"
    assert res.verified_on.isoformat() == "2026-12-23" and res.verified_by == "L02A" and res.evidence_grade == "A"
    assert res.licence == "CC BY 4.0" and res.licence_class is LicenceClass.OPEN_CC_BY
    assert res.commercial_use is CommercialUse.YES and res.status is Status.VERIFIED_OPEN
    assert res.redistribution == "ATTRIBUTION: requested" and res.evidence_note == "Invented row for tests."
    assert res.extra["verdict"] == "ATTRIBUTION" and res.extra["commercial_use_as_recorded"] == "YES: provisional"
    assert res.extra["quote_max14words"] == "a short quote" and res.cost is Cost.UNKNOWN


def test_l02b_rows_map_onto_resources(tmp_path, l02b_table):
    rows = [l02b_table.row(), l02b_table.row(id="L02B-091", hosted_or_self_hosted="hosted web service", verdict="ATTRIBUTION", licence_name="CC BY 4.0")]
    result = load_file(l02b_table.write(tmp_path / "b.tsv", rows))
    assert result.issues == [] and result.source.dialect == DIALECT_L02B
    first, second = result.resources
    assert first.name == "SYNTHETIC model" and first.kind is Kind.MODEL and first.access_route == "self-hosted" and first.verified_by == "L02B"
    assert first.licence_class is LicenceClass.OPEN_ATTRIBUTION_OTHER and first.commercial_use is CommercialUse.YES
    assert first.extra["commercial_use_as_recorded"] == "yes (MIT)" and first.extra["weights_available"] == "yes"
    assert second.kind is Kind.SERVICE and second.licence_class is LicenceClass.OPEN_CC_BY


def test_l02_rows_use_the_overrides_given(tmp_path, l02a_table):
    overrides = {
        "L02A-77": Override("L02A-77", "BLOCKER", LicenceClass.NONCOMMERCIAL_ONLY, None, None, None, Cost.FREE_ACADEMIC, "reason"),
    }
    row = l02a_table.row(id="L02A-77", verdict="BLOCKER", commercial_use="NO", licence_or_terms="Non-commercial")
    result = load_file(l02a_table.write(tmp_path / "a.tsv", [row]), overrides=overrides)
    assert result.issues == []
    res = result.resources[0]
    assert res.licence_class is LicenceClass.NONCOMMERCIAL_ONLY and res.cost is Cost.FREE_ACADEMIC and res.status is Status.RESTRICTED_OWNER_ACTION


def test_l02_restricted_row_without_override_is_an_error_but_still_fails_closed(tmp_path, l02a_table):
    row = l02a_table.row(id="L02A-77", verdict="RESTRICTED", commercial_use="CONDITIONAL")
    result = load_file(l02a_table.write(tmp_path / "a.tsv", [row]), overrides={})
    assert [where(i) for i in errors(result)] == [("a.tsv", 2, "verdict")]
    assert result.resources == []


@pytest.mark.parametrize(
    "fields, column",
    [
        ({"id": ""}, "id"),
        ({"verdict": "MAYBE"}, "verdict"),
        ({"evidence_grade": "D"}, "evidence_grade"),
        ({"date_read": "23 Dec 2026"}, "date_read"),
        ({"primary_url": "no address given"}, "primary_url"),
        ({"commercial_use": "SOMETIMES"}, "commercial_use"),
    ],
)
def test_l02a_negative_cases_name_file_row_and_column(tmp_path, l02a_table, fields, column):
    result = load_file(l02a_table.write(tmp_path / "a.tsv", [l02a_table.row(**fields)]))
    assert [where(i) for i in errors(result)] == [("a.tsv", 2, column)]
    assert result.resources == []


def test_l02_file_with_missing_columns_is_reported(tmp_path, l02b_table):
    header = [c for c in l02b_table.header if c != "notes"]
    path = tmp_path / "b.tsv"
    path.write_text("\t".join(header) + "\n" + "\t".join(l02b_table.row()[: len(header)]) + "\n", encoding="utf-8")
    result = load_file(path)
    assert result.resources == [] and [i.column for i in errors(result)] == ["notes"]


def test_forcing_a_dialect(tmp_path, l02a_table):
    path = l02a_table.write(tmp_path / "a.tsv", [l02a_table.row()])
    assert load_file(path, dialect=DIALECT_L02A).source.dialect == DIALECT_L02A


def test_l02_identifier_hygiene_applies_too(tmp_path, l02a_table):
    result = load_file(l02a_table.write(tmp_path / "a.tsv", [l02a_table.row(notes=f"ask {EMAIL}")]))
    assert result.resources == [] and "email address" in errors(result)[0].message
