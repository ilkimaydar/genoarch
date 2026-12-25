"""Scope guard, identifier hygiene, network and example-data rules for the package itself (research use only; every value is synthetic)."""

from __future__ import annotations

import ast
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
from genoarch_privacy_ext import _common

PACKAGE = Path(__file__).resolve().parents[1]
MODULES = sorted((PACKAGE / "genoarch_privacy_ext").glob("*.py"))
REPO = PACKAGE.parents[1]
DOCS = REPO / "docs" / "impl" / "IMP56"
SYNTHETIC = "SYNTHETIC, not a real person"

# Words this package must not use in anything it writes: a result here is a count against a named synthetic set, never a statement about a person, a
# treatment or whether a send is fit to happen. A data key that the Phenopacket format fixes is the one exact exception.
FORBIDDEN = [
    re.compile(p, re.I)
    for p in (
        r"\bdiagnos\w*",
        r"\btreatments?\b",
        r"\bdos(e|es|ing|age)\b",
        r"patient-ready",
        r"\bclinical(ly)?\b",
        r"\bsafe(ly|ty)?\b",
        r"\btherap\w*",
        r"\bprescri\w*",
        r"\bcure[sd]?\b",
        r"\bguarantee\w*",
        r"medical advice",
    )
]
ALLOWED_EXACT = {"diagnosis"}
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+" + "@" + r"[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b")
# built from parts, so that this file holds no workspace path itself
WORKSPACE_PATH = re.compile("(" + "|".join("/" + part for part in ("home/claude", "root/", "tmp/", "mnt/", "sessions/")) + ")")
SECRET_FIELD = re.compile(r"(_key|_secret|_token|password|passwd|api[_-]?key|bearer)$", re.I)
NETWORK_MODULES = {
    "urllib",
    "http",
    "requests",
    "httpx",
    "ssl",
    "ftplib",
    "smtplib",
    "aiohttp",
    "websocket",
    "websockets",
    "xmlrpc",
    "telnetlib",
    "imaplib",
    "poplib",
}
SHELL_MODULES = {"subprocess", "pty", "ctypes"}


def package_text_files():
    skip = {"__pycache__", ".pytest_cache"}
    return [p for p in sorted(PACKAGE.rglob("*")) if p.is_file() and not (set(p.parts) & skip) and p.suffix in {".py", ".md", ".json", ".toml", ".txt", ".tsv"}]


def string_constants(path: Path):
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            yield node.value


def test_no_string_or_docstring_in_the_modules_uses_a_forbidden_word():
    found = []
    for path in MODULES:
        for text in string_constants(path):
            if text in ALLOWED_EXACT:
                continue
            for pattern in FORBIDDEN:
                match = pattern.search(text)
                if match:
                    found.append(f"{path.name}: {match.group(0)}")
    assert found == []


def strings_of(node):
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for key, value in node.items():
            yield str(key)
            yield from strings_of(value)
    elif isinstance(node, list):
        for item in node:
            yield from strings_of(item)


def forbidden_in(text: str) -> bool:
    return text not in ALLOWED_EXACT and any(pattern.search(text) for pattern in FORBIDDEN)


def test_the_documents_and_data_files_use_no_forbidden_word():
    files = [p for p in package_text_files() if p.suffix in {".md", ".json", ".txt", ".tsv"}]
    if DOCS.is_dir():
        files += sorted(DOCS.glob("*.md"))
    assert files, "the README and the example files must exist"
    found = []
    for path in files:
        text = path.read_text(encoding="utf-8")
        if path.suffix == ".json":
            found += [f"{path.name}: {s[:30]}" for s in strings_of(json.loads(text)) if forbidden_in(s)]
        else:
            found += [f"{path.name}:{number}" for number, line in enumerate(text.splitlines(), 1) if forbidden_in(line)]
    assert found == []


def test_the_wording_scan_finds_what_it_is_meant_to_find():
    for text in ("this is a diagnosis", "the treatment plan", "a dose of", "patient-ready summary", "clinical use", "it is safe to send", "no guarantee"):
        assert any(pattern.search(text) for pattern in FORBIDDEN), text
    for text in ("treated as C3 until the record is corrected", "safeguard", "a count against a named reference set"):
        assert not any(pattern.search(text) for pattern in FORBIDDEN), text


def test_no_email_address_and_no_workspace_path_in_any_package_file():
    email, paths = [], []
    for path in package_text_files():
        text = path.read_text(encoding="utf-8")
        email += [path.name for _ in EMAIL.finditer(text)]
        if path.name != "test_scope_and_hygiene.py":
            paths += [path.name for _ in WORKSPACE_PATH.finditer(text)]
    assert email == [] and paths == []


def keys_of(node):
    if isinstance(node, dict):
        for key, value in node.items():
            yield str(key)
            yield from keys_of(value)
    elif isinstance(node, list):
        for item in node:
            yield from keys_of(item)


def test_no_field_in_any_json_file_is_named_like_a_secret():
    for path in sorted(PACKAGE.rglob("*.json")):
        assert [k for k in keys_of(json.loads(path.read_text(encoding="utf-8"))) if SECRET_FIELD.search(k)] == [], path.name


def test_every_example_and_fixture_file_says_it_is_synthetic():
    found = [p for p in sorted(PACKAGE.rglob("*")) if p.is_file() and ("examples" in p.parts or "fixtures" in p.parts) and "__pycache__" not in p.parts]
    assert found, "the worked example and the fixtures must exist"
    for path in found:
        if path.suffix == ".json":
            assert json.loads(path.read_text(encoding="utf-8"))["synthetic_notice"] == SYNTHETIC, path.name
        else:
            assert path.read_text(encoding="utf-8").startswith(SYNTHETIC), path.name


def test_the_golden_files_are_json_with_the_notice_or_text_that_says_so():
    goldens = sorted((PACKAGE / "tests" / "golden").glob("*"))
    assert goldens
    for path in goldens:
        text = path.read_text(encoding="utf-8")
        assert SYNTHETIC in text or "synthetic" in text.lower(), path.name


def test_no_module_imports_a_network_or_shell_library_and_only_the_gate_touches_socket():
    importers: dict[str, set[str]] = {}
    for path in MODULES:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = (
                [a.name for a in node.names]
                if isinstance(node, ast.Import)
                else [node.module or ""]
                if isinstance(node, ast.ImportFrom) and node.level == 0
                else []
            )
            for name in names:
                importers.setdefault(name.split(".")[0], set()).add(path.name)
    assert set(importers) & (NETWORK_MODULES | SHELL_MODULES) == set()
    assert importers.get("socket", set()) == {"gate.py"}  # only to count and refuse connection attempts in the AT-6 check


def test_importing_and_using_the_package_opens_no_connection():
    """Run in a fresh interpreter in which every connection function raises before the package is imported."""
    paths = [str(PACKAGE)] + [
        str(PACKAGE.parent / name)
        for name in (
            "genoarch_schema",
            "genoarch_privacy",
            "genoarch_gov",
            "genoarch_prov",
            "genoarch_variants",
            "genoarch_routing",
            "genoarch_interop",
            "genoarch_resources",
        )
    ]
    code = (
        "import socket, sys\n"
        f"sys.path[:0] = {paths!r}\n"
        "hits = []\n"
        "def trap(*a, **k):\n"
        "    hits.append(1)\n"
        "    raise OSError('blocked')\n"
        "socket.create_connection = socket.getaddrinfo = trap\n"
        "socket.socket.connect = socket.socket.connect_ex = trap\n"
        "import genoarch_privacy_ext as ext\n"
        "from genoarch_privacy import load_fixture_corpus\n"
        "from genoarch_privacy_ext.ladder import propose_generalisation\n"
        "from genoarch_privacy_ext.canary import run_canary_audit\n"
        "run_canary_audit(20)\n"
        "print(len(hits))\n"
    )
    run = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stderr[-400:]
    assert run.stdout.strip() == "0"


def test_the_pyproject_has_a_name_a_version_and_dependencies_only():
    tomllib = pytest.importorskip("tomllib")
    data = tomllib.loads((PACKAGE / "pyproject.toml").read_text(encoding="utf-8"))
    assert data["project"]["name"] == "genoarch-privacy-ext" and data["project"]["version"] == "0.1.0"
    assert set(data["project"]) <= {"name", "version", "requires-python", "dependencies", "description"}


def test_every_default_assumed_decision_is_listed_in_the_readme_with_its_id():
    readme = (PACKAGE / "README.md").read_text(encoding="utf-8")
    for assumption in _common.ASSUMPTIONS:
        assert assumption.decision_id in readme, assumption.decision_id
    assert "DEFAULT_ASSUMED" in readme and "UNVERIFIED" in readme


def test_every_assumption_is_labelled_and_has_a_named_default():
    assert {a.decision_id for a in _common.ASSUMPTIONS} == {"D-SF3-1", "D-SF3-2", "D-SF3-6", "LICENCE-F3-03", "LICENCE-F3-07"}
    for assumption in _common.ASSUMPTIONS:
        assert assumption.default and hasattr(_common, assumption.constant) and assumption.tasks
    assert _common.assumption_stamp("D-SF3-6", "D-SF3-1") == {"label": "DEFAULT_ASSUMED", "decisions": ["D-SF3-1", "D-SF3-6"]}
    with pytest.raises(ValueError):
        _common.assumption_stamp("D-SF3-99")
