"""Hygiene of what this package ships: no personal identifier, credential, home path or real endpoint in any file; every example labelled synthetic; and
no syntax or library name newer than Python 3.10."""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path

import pytest

PACKAGE_DIR = Path(__file__).resolve().parent.parent
SKIP_PARTS = {"__pycache__", ".pytest_cache", ".hypothesis", ".ruff_cache"}
TEXT_SUFFIXES = {".py", ".json", ".md", ".toml", ".txt", ".jsonl", ".cfg", ".ini"}


def package_files() -> list:
    return sorted(p for p in PACKAGE_DIR.rglob("*") if p.is_file() and not SKIP_PARTS & set(p.parts) and p.suffix in TEXT_SUFFIXES)


FILES = package_files()
# The patterns are written in pieces so that this file does not contain a string that matches them.
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+" + "@" + r"[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
SECRET_PATTERNS = {
    "github token": re.compile("gh" + r"[pousr]_[A-Za-z0-9]{20,}"),
    "hugging face token": re.compile("hf" + r"_[A-Za-z0-9]{20,}"),
    "api key": re.compile("sk" + r"-[A-Za-z0-9_-]{20,}"),
    "aws key": re.compile("AK" + r"IA[0-9A-Z]{16}"),
    "slack token": re.compile("xo" + r"x[baprs]-[A-Za-z0-9-]{10,}"),
    "private key": re.compile("-----" + r"BEGIN [A-Z ]*PRIVATE KEY"),
    "bearer token": re.compile("Bear" + r"er\s+[A-Za-z0-9._~+/=-]{20,}"),
    "jwt": re.compile("ey" + r"J[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{10,}\."),
}
HOME_PATH = re.compile(r"(?:/home/|/Users/|/root/|C:\\\\Users\\\\)[A-Za-z0-9._-]+")
URL = re.compile(r"[a-z][a-z0-9+.-]*://[^\s\"')>\]]+", re.IGNORECASE)
ALLOWED_URL_HOSTS = {"host.invalid", "x.invalid"}


def test_the_package_has_files_to_scan():
    assert len(FILES) >= 40


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.relative_to(PACKAGE_DIR).as_posix())
def test_no_file_holds_an_email_address_a_credential_a_home_path_or_a_real_endpoint(path):
    text = path.read_text(encoding="utf-8")
    assert not EMAIL.search(text), "email-like text"
    for label, pattern in SECRET_PATTERNS.items():
        assert not pattern.search(text), label
    assert not HOME_PATH.search(text), "a home directory path"
    for match in URL.finditer(text):
        host = re.sub(r"^[a-z][a-z0-9+.-]*://", "", match.group(0), flags=re.IGNORECASE).split("/")[0].split(":")[0]
        assert host in ALLOWED_URL_HOSTS, "unexpected endpoint: " + host


def test_every_example_input_is_labelled_synthetic_and_every_golden_output_starts_with_the_label():
    inputs = sorted((PACKAGE_DIR / "examples").glob("*.input.synthetic.json"))
    assert len(inputs) == 2
    for path in inputs:
        data = json.loads(path.read_text(encoding="utf-8"))
        assert data["example_marker"] == "SYNTHETIC_EXAMPLE_NOT_REAL_DATA" and data["header"].startswith("SYNTHETIC"), path.name
    for path in sorted((PACKAGE_DIR / "examples" / "golden").glob("*.txt")):
        assert path.read_text(encoding="utf-8").startswith("SYNTHETIC") or "refused" in path.read_text(encoding="utf-8"), path.name


def test_every_fixture_copy_keeps_its_synthetic_marker():
    for path in sorted((PACKAGE_DIR / "tests" / "fixtures").glob("*.json")):
        text = path.read_text(encoding="utf-8")
        assert "SYNTHETIC" in text or "PROPOSED_TEXT_PENDING_COUNSEL_REVIEW" in text, path.name


def test_synthetic_identifiers_in_the_examples_say_synth():
    for path in sorted((PACKAGE_DIR / "examples").glob("*.input.synthetic.json")):
        text = path.read_text(encoding="utf-8")
        for identifier in re.findall(r'"((?:usr|prj|org|att|case|gov)_[0-9a-z]*[0-9][0-9a-z]*)"', text):
            assert "synth" in identifier, (path.name, identifier)


def test_the_readme_says_that_every_example_is_synthetic_and_that_it_is_research_use_only():
    readme = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8")
    assert "SYNTHETIC" in readme and "research use only" in readme.lower() and "not legal advice" in readme.lower()


PY_FILES = [p for p in FILES if p.suffix == ".py"]
NEWER_NAMES = {"tomllib", "StrEnum", "ExceptionGroup", "BaseExceptionGroup", "TaskGroup", "batched", "LiteralString", "assert_never", "reveal_type", "Self"}
NEWER_ATTRIBUTES = {("datetime", "UTC"), ("typing", "override"), ("itertools", "batched"), ("enum", "StrEnum"), ("typing", "Self"), ("typing", "Never")}


@pytest.mark.parametrize("path", PY_FILES, ids=lambda p: p.relative_to(PACKAGE_DIR).as_posix())
def test_python_files_use_only_python_3_10_syntax_and_names(path):
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(path), feature_version=(3, 10))
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id in NEWER_NAMES and path.name != "test_hygiene.py":
            raise AssertionError("name newer than Python 3.10: " + node.id)
        if isinstance(node, ast.ImportFrom) and node.module in {"tomllib", "typing_extensions"} and path.name != "test_hygiene.py":
            raise AssertionError("import newer than Python 3.10: " + str(node.module))
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and (node.value.id, node.attr) in NEWER_ATTRIBUTES:
            raise AssertionError("attribute newer than Python 3.10: %s.%s" % (node.value.id, node.attr))
        if isinstance(node, ast.JoinedStr):
            segment = ast.get_source_segment(source, node) or ""
            quote = next((c for c in segment if c in "\"'"), "")
            for part in node.values:
                if isinstance(part, ast.FormattedValue):
                    inner = ast.get_source_segment(source, part.value) or ""
                    assert not (quote and quote in inner), "f-string reuses its own quote inside a replacement field (Python 3.12 only)"
                    assert "\\" not in inner, "backslash inside an f-string replacement field (Python 3.12 only)"
