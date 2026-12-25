"""Tests for Pin, Resource, Conflict and OwnerAction: every validation rule has a negative test."""

import hashlib

import pytest
from genoarch_resources import CommercialUse, Conflict, Cost, IntendedUse, Kind, LicenceClass, OwnerAction, OwnerActionKind, Pin, Severity, Status
from genoarch_resources.models import EMPTY_SHA256, check_url
from pydantic import ValidationError

CREDENTIAL_URL = "https://" + "user:pw" + "@" + "example.org/x"  # a URL with embedded credentials, built from fragments

DIGEST = hashlib.sha256(b"x").hexdigest()


# Pin


def test_pin_accepts_a_valid_pin_and_lowercases_the_digest():
    pin = Pin(path="data/file.tsv", sha256=DIGEST.upper(), size=1)
    assert pin.sha256 == DIGEST
    assert pin.url is None


@pytest.mark.parametrize("path", ["", "/abs/file", "a\\b", "a/../b", "./a", "a//b", "a/", "tab\there"])
def test_pin_rejects_unsafe_paths(path):
    with pytest.raises(ValidationError):
        Pin(path=path, sha256=DIGEST, size=1)


@pytest.mark.parametrize("digest", ["", "abc", "g" * 64, DIGEST[:-1], DIGEST + "0", 123])
def test_pin_rejects_bad_digests(digest):
    with pytest.raises(ValidationError):
        Pin(path="a", sha256=digest, size=1)


@pytest.mark.parametrize("size", [-1, True, 1.5, "7", None])
def test_pin_rejects_bad_sizes(size):
    with pytest.raises(ValidationError):
        Pin(path="a", sha256=DIGEST, size=size)


def test_pin_of_size_zero_needs_the_digest_of_the_empty_file():
    assert Pin(path="a", sha256=EMPTY_SHA256, size=0).size == 0
    with pytest.raises(ValidationError):
        Pin(path="a", sha256=DIGEST, size=0)


@pytest.mark.parametrize("url", ["ftp://example.org/a", "example.org/a", CREDENTIAL_URL, "https://example.org/a b", "https://"])
def test_pin_rejects_bad_urls(url):
    with pytest.raises(ValidationError):
        Pin(path="a", sha256=DIGEST, size=1, url=url)


def test_pin_is_immutable_and_forbids_unknown_fields():
    pin = Pin(path="a", sha256=DIGEST, size=1)
    with pytest.raises(ValidationError):
        pin.size = 2
    with pytest.raises(ValidationError):
        Pin(path="a", sha256=DIGEST, size=1, colour="red")


def test_check_url_accepts_plain_http_and_https():
    assert check_url("https://example.org/a?b=1") == "https://example.org/a?b=1"
    assert check_url("http://example.org") == "http://example.org"


# Resource


def test_resource_defaults_fail_closed(make_resource):
    row = make_resource()
    assert row.licence == "UNVERIFIED"
    assert row.licence_class is LicenceClass.UNKNOWN
    assert row.cost is Cost.UNKNOWN
    assert row.commercial_use is CommercialUse.UNKNOWN
    assert row.status is Status.CANDIDATE
    assert row.kind is Kind.DATA
    assert row.is_unverified
    assert row.platform_class == "U"


@pytest.mark.parametrize("rid", ["", " ", "-a", "a b", "a\tb", "x" * 129, "é1"])
def test_resource_rejects_bad_ids(make_resource, rid):
    with pytest.raises(ValidationError):
        make_resource(id=rid)


@pytest.mark.parametrize("rid", ["L02A-01", "DS02-001", "a.b:c/d+e_f", "9"])
def test_resource_accepts_plain_ids(make_resource, rid):
    assert make_resource(id=rid).id == rid


@pytest.mark.parametrize("field", ["name", "licence"])
def test_resource_rejects_empty_name_and_licence(make_resource, field):
    with pytest.raises(ValidationError):
        make_resource(**{field: "  "})


@pytest.mark.parametrize("grade", ["D", "a", "AA"])
def test_resource_rejects_bad_evidence_grade(make_resource, grade):
    with pytest.raises(ValidationError):
        make_resource(evidence_grade=grade)


@pytest.mark.parametrize("field", ["landing_url", "evidence_url"])
@pytest.mark.parametrize("url", ["not located", "ftp://example.org", CREDENTIAL_URL])
def test_resource_rejects_bad_urls(make_resource, field, url):
    with pytest.raises(ValidationError):
        make_resource(**{field: url})


def test_resource_rejects_duplicate_pin_paths(make_resource):
    pin = Pin(path="a", sha256=DIGEST, size=1)
    with pytest.raises(ValidationError):
        make_resource(pins=(pin, pin))


def test_resource_rejects_source_row_below_one(make_resource):
    with pytest.raises(ValidationError):
        make_resource(source_row=0)


def test_resource_is_immutable_and_forbids_unknown_fields(make_resource):
    row = make_resource()
    with pytest.raises(ValidationError):
        row.name = "other"
    with pytest.raises(ValidationError):
        make_resource(surprise="x")


def test_series_key_defaults_to_the_id(make_resource):
    assert make_resource(id="A-1").series_key == "A-1"
    assert make_resource(id="A-1", series="s").series_key == "s"


def test_pin_for_finds_a_pin_by_path(make_resource):
    pin = Pin(path="data/a", sha256=DIGEST, size=1)
    row = make_resource(pins=(pin,))
    assert row.pin_for("data/a") == pin
    assert row.pin_for("data/b") is None


def test_text_blob_joins_free_text_lowercased_and_collapsed(make_resource):
    row = make_resource(licence="Some  Licence", evidence_note="A Note", extra={"x": "Extra  Words"})
    blob = row.text_blob()
    assert "some licence" in blob and "a note" in blob and "extra words" in blob
    assert blob == blob.lower()


@pytest.mark.parametrize("status, expected", [(Status.CANDIDATE, True), (Status.VERIFIED_OPEN, False), (Status.REJECTED, False)])
def test_is_unverified_only_for_candidates(make_resource, status, expected):
    assert make_resource(status=status).is_unverified is expected


# Conflict and OwnerAction


def test_conflict_and_owner_action_are_plain_records():
    conflict = Conflict(resource_id="A", source_row=None, rule_id="FIELD:X", severity=Severity.BLOCK, code="X", message="m", intended_use=IntendedUse.RESEARCH)
    action = OwnerAction(resource_id="A", name="n", kind=OwnerActionKind.DECIDE_OR_AGREE, reason="r", licence_class=LicenceClass.UNKNOWN)
    assert conflict.source_row is None
    assert action.evidence_url is None
    with pytest.raises(ValidationError):
        conflict.code = "Y"
