"""No file in the package holds an email address, a credential or an institutional proxy address, and every fixture says it is synthetic.

The patterns are assembled from fragments so that this file does not match its own scan.
"""
import json
import re
from pathlib import Path

import pytest

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
AT = chr(64)
SKIPPED_DIRS = {"__pycache__", ".hypothesis", ".pytest_cache", ".ruff_cache"}
TEXT_SUFFIXES = {".py", ".json", ".jsonl", ".md", ".toml", ".txt", ".cfg", ".ini", ".yml", ".yaml"}

EMAIL = re.compile("[A-Za-z0-9._%+-]+" + AT + "[A-Za-z0-9-]+(?:\\.[A-Za-z0-9-]+)+")
CREDENTIALS = [
    re.compile(pattern)
    for pattern in (
        "gh" + "p_[A-Za-z0-9]{20,}",
        "github" + "_pat_[A-Za-z0-9_]{20,}",
        "s" + "k-[A-Za-z0-9_-]{20,}",
        "h" + "f_[A-Za-z0-9]{20,}",
        "xo" + "x[abp]-[A-Za-z0-9-]{10,}",
        "AK" + "IA[0-9A-Z]{16}",
        "AI" + "za[0-9A-Za-z_-]{30,}",
        "ya" + "29\\.[0-9A-Za-z_-]{20,}",
        "-----BEGIN [A-Z ]*PRIVATE" + " KEY-----",
        "Bear" + "er [A-Za-z0-9._~+/=-]{20,}",
    )
]
PROXY = re.compile("(?:ez" + "proxy|lib" + "proxy|\\.id" + "m\\.oclc|proxy\\.[a-z0-9-]+\\.(?:edu|ac\\.[a-z]{2}))", re.IGNORECASE)


def package_files() -> list:
    return sorted(
        path for path in PACKAGE_ROOT.rglob("*")
        if path.is_file() and path.suffix in TEXT_SUFFIXES and not (set(path.relative_to(PACKAGE_ROOT).parts) & SKIPPED_DIRS)
    )


def findings(text: str) -> list:
    found = [("email", m.group(0)[:3]) for m in EMAIL.finditer(text)]
    found += [("credential", m.group(0)[:3]) for pattern in CREDENTIALS for m in pattern.finditer(text)]
    found += [("proxy", m.group(0)[:3]) for m in PROXY.finditer(text)]
    return found


def test_the_scan_sees_the_package_files_it_is_meant_to_scan():
    names = {path.name for path in package_files()}
    assert {"case.py", "conftest.py", "CaseSpec.schema.json", "pyproject.toml", "test_hygiene.py"} <= names
    assert len(names) >= 40


@pytest.mark.parametrize(
    "sample",
    [
        "write to some.person" + AT + "example.invalid",
        "token = gh" + "p_" + "a" * 30,
        "key=s" + "k-" + "b" * 30,
        "https://login.ez" + "proxy.example.invalid/x",
        "-----BEGIN RSA PRIVATE" + " KEY-----",
        "Authorization: Bear" + "er " + "c" * 30,
    ],
)
def test_the_scanner_catches_each_class_it_looks_for(sample):
    assert findings(sample)


def test_the_scanner_ignores_ordinary_text_hashes_and_the_placeholder_token():
    assert findings("sha256:" + "ab" * 32 + " YOUR_TOKEN_HERE case_synth00001 hp:0001250 2026-12-23") == []


def test_no_file_holds_an_email_address_a_credential_or_a_proxy_address():
    report = {}
    for path in package_files():
        hits = findings(path.read_text(encoding="utf-8"))
        if hits:
            report[str(path.relative_to(PACKAGE_ROOT))] = sorted({kind for kind, _ in hits})
    assert report == {}, report


def test_every_json_fixture_and_example_says_it_is_synthetic():
    unmarked = []
    for folder in ("tests/fixtures", "examples"):
        for path in sorted((PACKAGE_ROOT / folder).rglob("*.json")):
            if "synthetic" not in path.read_text(encoding="utf-8").lower():
                unmarked.append(str(path.relative_to(PACKAGE_ROOT)))
    assert unmarked == []


def test_the_synthetic_examples_carry_the_header_field_synthetic_true():
    paths = sorted((PACKAGE_ROOT / "examples").rglob("*.json"))
    assert paths, "the examples folder is empty"
    assert [str(p.relative_to(PACKAGE_ROOT)) for p in paths if json.loads(p.read_text(encoding="utf-8")).get("synthetic") is not True] == []
