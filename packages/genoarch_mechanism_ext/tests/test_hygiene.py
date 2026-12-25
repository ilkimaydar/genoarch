"""Hygiene: no network, no identifiers, no workspace paths, no token-like text, the scope-guard wording and the SYNTHETIC headers."""

from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import sys

import pytest
from genoarch_mechanism_ext.defaults import RUO_NOTICE
from genoarch_mechanism_ext.lint import FORBIDDEN, identifier_hits, wording_hits
from helpers import GOLDEN, PACKAGE, SIBLINGS

ENV_PATHS = os.pathsep.join(str(p) for p in [PACKAGE, *(PACKAGE.parent / name for name in SIBLINGS)])
TEXT_SUFFIXES = {".py", ".md", ".json", ".toml", ".txt", ".tsv", ".cfg"}
FILES = sorted(p for p in PACKAGE.rglob("*") if p.is_file() and p.suffix in TEXT_SUFFIXES and "__pycache__" not in p.parts and ".pytest_cache" not in p.parts)
MODULES = sorted((PACKAGE / "genoarch_mechanism_ext").glob("*.py"))
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z]{2,}")
HANDLE = re.compile(r"(?<![\w.])@[A-Za-z][A-Za-z0-9_-]{2,}")
PATHS = ("/home/" + "claude", "/ro" + "ot/", "/tm" + "p/", "C:\\Users")
TOKENS = [
    re.compile(p)
    for p in (
        r"gh[pousr]_[A-Za-z0-9]{20,}",
        r"sk-[A-Za-z0-9]{20,}",
        r"AKIA[0-9A-Z]{16}",
        r"-----BEGIN [A-Z ]*PRIVATE KEY",
        r"eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{10,}",
    )
]
NETWORK = {"socket", "ssl", "http", "http.client", "urllib.request", "urllib3", "requests", "httpx", "aiohttp", "ftplib", "smtplib", "websockets", "asyncio"}


def test_the_files_are_found():
    assert len(FILES) > 30 and MODULES


@pytest.mark.parametrize("path", FILES, ids=lambda p: str(p.relative_to(PACKAGE)))
def test_no_email_handle_path_or_token_in_any_file(path):
    text = path.read_text(encoding="utf-8")
    assert not EMAIL.findall(text.replace("noreply@invalid", "")), "an email-shaped string"
    code_lines = [line for line in text.splitlines() if not line.lstrip().startswith("@")]  # a line that starts with @ is a decorator
    assert not [h for line in code_lines for h in HANDLE.findall(line)], "a handle"
    assert not [p for p in PATHS if p in text], "an absolute workspace path"
    assert not [t.pattern for t in TOKENS if t.search(text)], "a token-like string"


def test_importing_the_package_adds_no_network_module():
    code = """
import sys
import genoarch_schema, genoarch_prov, genoarch_resources, genoarch_connectors, genoarch_interop, genoarch_mechanism, genoarch_omics
before = set(sys.modules)
import genoarch_mechanism_ext, genoarch_mechanism_ext.example, genoarch_mechanism_ext.__main__
added = set(sys.modules) - before
print(sorted(added & %r))
""" % (NETWORK,)
    env = {"PATH": os.environ.get("PATH", ""), "PYTHONPATH": ENV_PATHS}
    result = subprocess.run([sys.executable, "-c", code], cwd=PACKAGE.parents[1], env=env, capture_output=True, text=True, timeout=60, check=False)
    assert result.returncode == 0, result.stderr[-1000:]
    assert result.stdout.strip() == "[]"


def test_no_module_calls_a_network_or_process_api():
    banned = {"socket", "urllib", "http", "requests", "httpx", "subprocess", "ftplib", "smtplib"}
    for path in MODULES:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names = (
                [a.name.split(".")[0] for a in node.names]
                if isinstance(node, ast.Import)
                else ([node.module.split(".")[0]] if isinstance(node, ast.ImportFrom) and node.module and node.level == 0 else [])
            )
            assert not (set(names) & banned), (path.name, names)


def test_the_conftest_refuses_a_socket_connection():
    import socket

    with pytest.raises(Exception):
        socket.create_connection(("127.0.0.1", 9), timeout=0.2)


def test_the_golden_output_passes_the_scope_guard_wording():
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    assert wording_hits(golden, allow=("excluded", "dosage"), allow_text=(RUO_NOTICE,)) == []


def test_excluded_is_used_for_sources_never_for_candidates():
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    from genoarch_mechanism_ext.lint import strings_of

    for _, text in strings_of(golden):
        assert not re.search(r"(gene|candidate|hypothes|variant)[^.]{0,40}excluded", text, re.I), text


def _literals(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    skip = set()
    for node in ast.walk(tree):  # docstrings are documentation, not emitted text
        if (
            isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
            and node.body
            and isinstance(node.body[0], ast.Expr)
            and isinstance(getattr(node.body[0], "value", None), ast.Constant)
        ):
            skip.add(id(node.body[0].value))
    return [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in skip]


@pytest.mark.parametrize("path", [p for p in MODULES if p.name not in ("lint.py",)], ids=lambda p: p.name)
def test_no_string_the_code_can_emit_uses_forbidden_wording(path):
    allowed_words = {
        "excluded",
        "dosage",
        "clinical",
        "clinically",
    }  # `clinical_geneticist` is a role value; RUO_NOTICE says what the output is not; licence sources are "excluded"
    hits = []
    for text in _literals(path):
        for word, pattern in [(w, re.compile(r"(?<![A-Za-z])" + re.escape(w) + r"(?![A-Za-z])", re.I)) for w in FORBIDDEN]:
            roles = ("clinical_geneticist", "clinical geneticist", "clinically accessible", "clinician-facing")  # the reviewer's role and IMP28's resolver text
            if word in allowed_words and (word not in ("clinical", "clinically") or text in (RUO_NOTICE,) or any(r in text for r in roles)):
                continue
            if pattern.search(text):
                hits.append((word, text[:80]))
    assert hits == []


def test_the_notice_names_what_the_output_is_not():
    assert RUO_NOTICE.startswith("Research use only") and "not medical advice" in RUO_NOTICE


def test_every_example_text_file_starts_with_the_synthetic_line():
    for path in (PACKAGE / "examples").rglob("*"):
        if path.is_file() and path.suffix in {".txt", ".tsv", ".md"}:
            assert path.read_text(encoding="utf-8").splitlines()[0] == "SYNTHETIC, not a real person", path.name


def test_the_golden_has_no_identifier_shaped_string():
    assert identifier_hits(json.loads(GOLDEN.read_text(encoding="utf-8"))) == []


def test_hash_fields_are_not_named_like_secrets():
    banned = re.compile(r'"[a-z_]*(_key|_secret|_token)"\s*:')
    for path in (PACKAGE / "examples").rglob("*.json"):
        if "fixtures" in path.parts:  # the replay fixtures use the connectors package's own field names
            continue
        assert not banned.search(path.read_text(encoding="utf-8")), path.name


def test_pyproject_has_only_name_version_and_dependencies():
    import tomllib

    data = tomllib.loads((PACKAGE / "pyproject.toml").read_text(encoding="utf-8"))
    assert data["project"]["name"] == "genoarch-mechanism-ext" and data["project"]["version"] == "0.1.0" and data["project"]["dependencies"]
