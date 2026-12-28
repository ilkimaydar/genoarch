"""Hygiene: no personal identifier leaves the package (the case id is never in a request), and no file of the package carries an address, a token or a
proxy host."""

from __future__ import annotations

import json
import re

import pytest
from genoarch_connectors.fixtures_io import load_directory
from genoarch_safety import S14Input
from genoarch_safety.fixtures import build_worked_example_fixtures
from genoarch_safety.sources import SOURCES, SafetySourceAdapter
from pydantic import ValidationError

from .helpers import EMAIL_SHAPED, EXAMPLES, GOV_ID_SHAPED, PACKAGE_DIR, PHONE_SHAPED, example_input, one_subject_input

SCAN_SUFFIXES = {".py", ".md", ".json", ".toml", ".txt", ".tsv", ".cfg"}
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
TOKEN_SHAPES = (
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"\bsk-[A-Za-z0-9]{20,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"),
    re.compile(r"\bhf_[A-Za-z0-9]{20,}"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{30,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{10,}\."),
)
CREDENTIAL_ASSIGNMENT = re.compile(r"(?i)\b(api[_-]?key|secret|token|passw(or)?d|bearer)\b\s*[:=]\s*['\"][^'\"]{8,}['\"]")
PROXY_OR_SESSION = re.compile(r"(?i)\b(proxy\.[a-z0-9.-]+|session[_-]?id\s*[:=]|sessions/[a-z0-9-]{8,}|x-api" + "-key)\\b")


def package_files():
    for path in sorted(PACKAGE_DIR.rglob("*")):
        if path.is_file() and path.suffix in SCAN_SUFFIXES and "__pycache__" not in path.parts and ".pytest_cache" not in path.parts:
            yield path


def test_the_case_id_is_in_no_request_no_fixture_and_no_request_key():
    inp = example_input()
    for fixture in build_worked_example_fixtures(inp):
        blob = repr(fixture.request) + fixture.key + (fixture.request.body or b"").decode("utf-8", "replace")
        assert inp.case_id not in blob, fixture.fixture_id
    for path in sorted((EXAMPLES / "fixtures").rglob("*.json")):
        assert inp.case_id not in path.read_text(encoding="utf-8"), path.name


def test_every_request_is_built_from_public_identifiers_and_carries_no_identifying_header():
    inp = example_input()
    seen = 0
    for subject in inp.subjects:
        for spec in SOURCES.values():
            if spec.scope != subject.kind:
                continue
            request = SafetySourceAdapter(spec).build_request(subject=subject, as_of=None)
            names = {name for name, _ in request.headers}
            assert names <= {"accept", "content-type"}, names  # no user-agent, from, authorization or cookie: the shared transport adds its own generic agent
            assert all("@" not in value for _, value in request.headers) and request.method in ("GET", "POST") and request.url.startswith("https://")
            assert inp.case_id not in repr(request)
            seen += 1
    assert seen >= 13


@pytest.mark.parametrize("value", [EMAIL_SHAPED, PHONE_SHAPED, GOV_ID_SHAPED, "1234567890123"])
def test_a_personal_looking_value_cannot_be_the_case_id(value):
    data = one_subject_input(0).model_dump(mode="json", exclude_none=True)
    with pytest.raises(ValidationError):
        S14Input.model_validate({**data, "case_id": value})


@pytest.mark.parametrize("value", [EMAIL_SHAPED, GOV_ID_SHAPED])
def test_a_personal_looking_value_cannot_be_a_gene_or_compound_name(value):
    data = one_subject_input(0).model_dump(mode="json", exclude_none=True)
    data["subjects"][0]["gene"]["symbol"] = value
    with pytest.raises(ValidationError):
        S14Input.model_validate(data)
    data = one_subject_input(1).model_dump(mode="json", exclude_none=True)
    data["subjects"][0]["compound"]["names"] = [value]
    with pytest.raises(ValidationError):
        S14Input.model_validate(data)


def test_no_file_of_the_package_holds_an_address_a_token_a_credential_or_a_proxy_host():
    scanned = 0
    for path in package_files():
        text = path.read_text(encoding="utf-8", errors="replace")
        scanned += 1
        assert not EMAIL.search(text), path
        for pattern in TOKEN_SHAPES:
            assert not pattern.search(text), (path, pattern.pattern)
        assert not CREDENTIAL_ASSIGNMENT.search(text), path
        assert not PROXY_OR_SESSION.search(text), path
    assert scanned >= 25


def test_the_scanner_can_fail():
    """Negative control: each pattern matches a value built at run time."""
    assert EMAIL.search(EMAIL_SHAPED)
    assert TOKEN_SHAPES[0].search("ghp" + "_" + "a" * 24) and TOKEN_SHAPES[2].search("AKIA" + "A" * 16)
    assert CREDENTIAL_ASSIGNMENT.search('api_key = "' + "x" * 12 + '"') and PROXY_OR_SESSION.search("proxy." + "host.internal")


def test_the_example_files_open_with_the_synthetic_header():
    data = json.loads((EXAMPLES / "s14_input.synthetic.json").read_text(encoding="utf-8"))
    assert data["header"].startswith("SYNTHETIC, not a real person")
    paths = sorted((EXAMPLES / "fixtures" / "synthetic").glob("*.json"))
    assert len(paths) == 13 and len(load_directory(EXAMPLES / "fixtures")) == 13
    for path in paths:
        assert path.name.startswith("SYNTHETIC_")
        fixture = json.loads(path.read_text(encoding="utf-8"))
        assert fixture["synthetic"] is True and fixture["kind"] == "SYNTHETIC" and fixture["note"].startswith("SYNTHETIC, not a real person")
