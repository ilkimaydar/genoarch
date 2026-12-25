"""Release hygiene of the package itself: no address, token, proxy host or personal identifier in any file; Python 3.10 syntax; every example says it is
SYNTHETIC; no wording that the research-use-only line forbids; a README that names its shims."""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path

import pytest

PACKAGE_DIR = Path(__file__).resolve().parent.parent
TEXT_SUFFIXES = {".py", ".md", ".json", ".toml", ".tsv", ".csv", ".txt", ".cfg", ".yml", ".yaml"}
AT = chr(64)
EMAIL = re.compile("[A-Za-z0-9._%+-]+" + AT + "[A-Za-z0-9-]+" + r"\.[A-Za-z]{2,}")
KEY_PREFIXES = ("sk" + "-", "gh" + "p_", "gh" + "o_", "AK" + "IA", "xox" + "b-", "eyJ" + "hbGci")
PROXY_WORDS = ("proxy" + "-host", "hpc" + ".", "login" + "-node", "session" + "_id=")
FORBIDDEN_WORDS = ("diag" + "nosis", "patient" + "-ready", "pathogenic call " + "for care")
LONG_HEX_ASSIGNMENT = re.compile(r"(?i)(api|key|secret|token|passw|auth|credential|access)\w*\s*[:=]\s*[\"'][A-Za-z0-9+/_-]{20,}[\"']")


def package_files():
    for path in sorted(PACKAGE_DIR.rglob("*")):
        if path.is_file() and path.suffix in TEXT_SUFFIXES and "__pycache__" not in path.parts and ".pytest_cache" not in path.parts:
            yield path


def test_there_are_files_to_scan():
    names = {p.name for p in package_files()}
    assert {"pyproject.toml", "README.md", "common.py", "8d_input.synthetic.json", "example_r0.input.json"} <= names


def test_no_file_holds_an_address_a_key_shaped_value_or_a_proxy_or_session_string():
    for path in package_files():
        text = path.read_text(encoding="utf-8")
        assert not EMAIL.search(text), path.name
        for prefix in KEY_PREFIXES:
            assert prefix not in text, (path.name, "key prefix")
        for word in PROXY_WORDS:
            assert word not in text, (path.name, "proxy or session text")
        assert not LONG_HEX_ASSIGNMENT.search(text), (path.name, "secret-shaped assignment")


def test_hash_fields_are_named_for_what_they_are():
    for path in sorted((PACKAGE_DIR / "genoarch_routing").glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | {n.arg for n in ast.walk(tree) if isinstance(n, ast.arg)}
        names |= {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
        bad = {name for name in names if re.search(r"(hash|digest|sha)", name, re.I) and re.search(r"(_key|_secret|_token)$", name, re.I)}
        assert not bad, (path.name, bad)


def test_every_python_file_parses_as_python_3_10():
    for path in package_files():
        if path.suffix == ".py":
            ast.parse(path.read_text(encoding="utf-8"), filename=str(path), feature_version=(3, 10))


def test_no_python_file_uses_syntax_newer_than_3_10():
    for path in package_files():
        if path.suffix != ".py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            assert type(node).__name__ not in {"TypeAlias", "TryStar"}, path.name  # `type` statements and `except*` are 3.12 and 3.11
            if isinstance(node, ast.Attribute) and node.attr == "UTC" and isinstance(node.value, ast.Name) and node.value.id == "datetime":
                pytest.fail(path.name + " uses datetime.UTC (3.11)")


def test_every_json_example_says_it_is_synthetic_or_a_snapshot():
    for path in sorted((PACKAGE_DIR / "tests" / "fixtures").rglob("*.json")) + sorted((PACKAGE_DIR / "examples").rglob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        label = data.get("_label") if isinstance(data, dict) else None
        assert isinstance(label, str) and label.startswith(("SYNTHETIC", "SNAPSHOT")), path.name


def test_every_other_fixture_names_itself_synthetic():
    for path in sorted((PACKAGE_DIR / "tests" / "fixtures").rglob("*")):
        if path.is_file() and path.suffix in (".tsv", ".csv"):
            assert "synthetic" in path.name, path.name


def test_no_generated_text_in_the_package_uses_the_forbidden_wording():
    for path in package_files():
        if path.name == "common.py" or "tests" in path.relative_to(PACKAGE_DIR).parts[:1] and path.suffix == ".py":
            continue  # the stand-in lint lists the words it looks for, and the tests build the same words from pieces
        text = path.read_text(encoding="utf-8").lower()
        for word in FORBIDDEN_WORDS:
            assert word not in text, (path.name, word)


def test_the_pyproject_has_name_version_and_dependencies_only():
    text = (PACKAGE_DIR / "pyproject.toml").read_text(encoding="utf-8")
    assert 'name = "genoarch-routing"' in text and 'version = "0.1.0"' in text and "dependencies" in text
    for word in ("[project.scripts]", "[project.urls]", "homepage", "authors"):
        assert word not in text.lower(), word


def test_the_readme_names_the_shims_and_what_the_package_does_not_do():
    text = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8")
    for needle in ("integration shim", "UNVERIFIED", "does not", "SYNTHETIC", "Research use only"):
        assert needle in text, needle
