"""B2: Orphadata release ingest, format contract, pin, diff and fall-back (SYNTHETIC files; the element names are UNVERIFIED stand-ins)."""

from datetime import date

import pytest
from genoarch_landscape.sources import SourceError
from genoarch_landscape_ext import orphadata
from genoarch_landscape_ext.orphadata import FormatError, check_contract, diff_releases, parse_release, release_pin, select_release

from .helpers import r12_fixture, release_body, xml_with


def test_both_example_releases_parse_and_equal_the_r12_fixture_entries():
    fixture = r12_fixture()["orphadata_releases"]
    for index in (0, 1):
        release = parse_release(release_body(index))
        assert release.to_replay() == fixture[index]


def test_the_synonym_table_holds_every_synonym_of_the_r12_fixture_and_the_extra_synonym():
    table = parse_release(release_body(1)).synonym_table()
    for text, ids in r12_fixture()["oopd"]["synonyms"].items():
        assert table[text] == tuple(ids)
    assert table["synthetic channelopathy type b"] == ("SYNTH:ORPHA_2001",)


def test_contract_report_of_a_good_file():
    report = check_contract(release_body(1))
    assert (report.ok, report.issue, report.n_disorders, report.version, report.released) == (True, None, 5, "SYNTHETIC-2026-12", "2026-12")


BAD = {
    "doctype_refused": lambda b: b"<!DOCTYPE x [<!ENTITY a 'b'>]>" + b,
    "not_well_formed": lambda b: b[:-30],
    "wrong_root": lambda b: b.replace(b"OrphadataRelease", b"Other"),
    "missing_element:Release": lambda b: b.replace(b"<Release", b"<Relase"),
    "missing_version": lambda b: b.replace(b'version="SYNTHETIC-2026-12"', b'version=""'),
    "bad_release_month": lambda b: b.replace(b'released="2026-12"', b'released="2026-13"'),
    "missing_element:DisorderList": lambda b: b.replace(b"DisorderList", b"Disorders"),
    "missing_element:OrphaId": lambda b: b.replace(b"<OrphaId>SYNTH:ORPHA_1001</OrphaId>", b""),
    "bad_identifier": lambda b: b.replace(b"SYNTH:ORPHA_1001", b"ORPHA-xx-1"),
    "duplicate_id": lambda b: b.replace(b"SYNTH:ORPHA_9001", b"SYNTH:ORPHA_1001"),
    "unknown_value:class": lambda b: b.replace(b"1-9/100,000", b"about one in many"),
    "unknown_value:type": lambda b: b.replace(b"Point prevalence", b"Whenever"),
    "bad_flag": lambda b: b.replace(b"<GeneAssociation>true</GeneAssociation>", b"<GeneAssociation>maybe</GeneAssociation>", 1),
    "no_disorders": lambda b: b[: b.index(b"<Disorder>")] + b"</DisorderList></OrphadataRelease>",
}


@pytest.mark.parametrize("code", sorted(BAD))
def test_a_drifted_file_is_refused_with_one_closed_code(code):
    body = BAD[code](release_body(1))
    with pytest.raises(FormatError) as err:
        parse_release(body)
    assert err.value.code == code
    assert check_contract(body).issue == code and not check_contract(body).ok


def test_a_bad_number_is_refused():
    body = xml_with(release_body(1), "</PrevalenceGeographic>", "</PrevalenceGeographic><AveragePer100k>lots</AveragePer100k>")
    with pytest.raises(FormatError, match="bad_number"):
        parse_release(body)


def test_an_average_is_kept_as_a_number():
    body = xml_with(release_body(1), "</PrevalenceGeographic>", "</PrevalenceGeographic><AveragePer100k>2.5</AveragePer100k>")
    assert parse_release(body).disorders[0].epidemiology[0].avg_per_100k == 2.5


def test_a_file_above_the_size_limit_is_refused(monkeypatch):
    monkeypatch.setattr(orphadata, "MAX_XML_BYTES", 100)
    with pytest.raises(FormatError, match="too_large"):
        parse_release(release_body(1))


def test_the_error_never_repeats_the_offending_text():
    body = release_body(1).replace(b"1-9/100,000", b"SECRET-LOOKING-TEXT")
    with pytest.raises(FormatError) as err:
        parse_release(body)
    assert "SECRET" not in str(err.value) and "SECRET" not in repr(err.value)


def test_a_gene_association_that_is_absent_stays_unknown():
    release = parse_release(release_body(1))
    unknown = [d.orpha_id for d in release.disorders if d.gene_association is None]
    assert unknown == ["SYNTH:ORPHA_9001", "SYNTH:ORPHA_G200", "SYNTH:ORPHA_M201"]
    assert not set(unknown) & set(release.to_replay()["gene_association"])


def test_numeric_identifiers_become_orpha_form():
    assert orphadata.normalise_orpha_id(" 79241 ") == "ORPHA:79241"
    assert orphadata.normalise_orpha_id("MONDO:0001234") == "MONDO:0001234"
    with pytest.raises(FormatError):
        orphadata.normalise_orpha_id("EFO:0001")


def test_the_diff_between_the_two_example_releases():
    old, new = parse_release(release_body(0)), parse_release(release_body(1))
    diff = diff_releases(old, new)
    assert diff.added == ("SYNTH:ORPHA_9001", "SYNTH:ORPHA_G200", "SYNTH:ORPHA_M201")
    assert diff.removed == () and diff.gene_association_changed == ()
    assert diff.epidemiology_changed == ("SYNTH:ORPHA_2001",)  # the class changed from Unknown to 1-9/1,000,000
    assert diff_releases(new, new).empty and not diff.empty
    assert diff_releases(new, old).removed == diff.added


def test_the_release_pin_is_month_resolution_licence_b():
    pin = release_pin(parse_release(release_body(1)), "2026-12-23T10:00:00Z")
    assert (pin["licence_class"], pin["asof_support"], pin["released"], pin["version"]) == ("B", "approximate", "2026-12", "SYNTHETIC-2026-12")
    assert release_pin(parse_release(release_body(1)), "2026-12-23T10:00:00Z", "exact")["asof_support"] == "exact"


def test_the_newest_valid_release_is_used_with_its_age():
    files = [("2026-07", release_body(0)), ("2026-12", release_body(1))]
    choice = select_release(files, date(2026, 12, 25))
    assert (choice.item.version, choice.fell_back, choice.position, choice.age_days) == ("SYNTHETIC-2026-12", False, 0, 24)


def test_a_drifted_newest_release_falls_back_to_the_older_one_and_says_so():
    drifted = release_body(1).replace(b"1-9/100,000", b"new value")
    choice = select_release([("2026-07", release_body(0)), ("2026-12", drifted)], date(2026, 12, 25))
    assert choice.fell_back and choice.item.version == "SYNTHETIC-2026-07" and choice.age_days == 177


def test_a_file_whose_own_month_differs_from_the_listed_one_counts_as_drifted():
    choice = select_release([("2026-07", release_body(0)), ("2027-01", release_body(1))], date(2027, 1, 5))
    assert choice.fell_back and choice.item.released == "2026-07"


def test_no_valid_release_is_a_typed_error_not_an_empty_result():
    with pytest.raises(SourceError) as err:
        select_release([("2026-12", b"<nothing/>")], date(2026, 12, 25))
    assert err.value.status == "NOT_ASSESSED_ERROR"


def test_a_listed_month_must_be_well_formed():
    with pytest.raises(ValueError):
        select_release([("December 2026", release_body(1))], date(2026, 12, 25))
