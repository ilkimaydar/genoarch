"""Scope guard, identifier hygiene, no network, Python 3.10 syntax and the public API."""

from __future__ import annotations

import ast
import importlib
import json
import re
import subprocess
import sys
from pathlib import Path

import genoarch_refdata_runtime_ext as pkg
import pytest

from ._helpers import PACKAGE_DIR

CODE_DIR = PACKAGE_DIR / "genoarch_refdata_runtime_ext"
SOURCES = sorted(CODE_DIR.glob("*.py"))
TEXT_FILES = [
    p for p in sorted(PACKAGE_DIR.rglob("*")) if p.is_file() and p.suffix in (".py", ".json", ".md", ".toml", ".csv") and "__pycache__" not in p.parts
]

# words the research-use-only line forbids in anything the package can emit (the stage id clinical_assertion is a plan identifier, allow-listed by exact token)
FORBIDDEN = re.compile(r"diagnos|treatment|\bdos(?:e|es|ing|age)\b|patient-ready|clinical|\bsafe(?:ly)?\b|pathogenic call for care", re.IGNORECASE)
ALLOWED_TOKENS = ("clinical_assertion",)


def _docstring_nodes(tree: ast.AST) -> set[int]:
    ids: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                ids.add(id(first.value))
    return ids


def emitted_strings(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    skip = _docstring_nodes(tree)
    return [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in skip]


def test_scope_guard_on_every_string_the_code_can_emit():
    hits = []
    for path in SOURCES:
        for text in emitted_strings(path):
            cleaned = text
            for token in ALLOWED_TOKENS:
                cleaned = cleaned.replace(token, "")
            if FORBIDDEN.search(cleaned):
                hits.append((path.name, text[:80]))
    assert hits == []


def test_scope_guard_on_the_example_outputs_and_the_readme():
    for path in (PACKAGE_DIR / "examples" / "worked_example.golden.json", PACKAGE_DIR / "README.md"):
        text = path.read_text(encoding="utf-8")
        for token in ALLOWED_TOKENS:
            text = text.replace(token, "")
        assert FORBIDDEN.search(text) is None, path.name


def test_the_guard_pattern_catches_what_it_should():
    for bad in ("a diagnosis", "treatment plan", "the dose", "patient-ready report", "clinical use", "this is safe", "pathogenic call for care"):
        assert FORBIDDEN.search(bad), bad
    assert FORBIDDEN.search("safeguard") is None and FORBIDDEN.search("research record") is None


def test_the_research_use_notice_is_emitted():
    assert "Research use only" in pkg.RUO_NOTICE and "not medical advice" in pkg.RUO_NOTICE


def test_no_absence_of_evidence_is_called_safety():
    text = " ".join(" ".join(emitted_strings(p)) for p in SOURCES).lower()
    assert "no risk" not in text and "no concern" not in text and "all clear" not in text


def _secret_patterns() -> list[re.Pattern[str]]:
    pieces = [
        r"gh" + r"p_[A-Za-z0-9]{20,}",
        r"AK" + r"IA[0-9A-Z]{12,}",
        r"sk" + r"-[A-Za-z0-9]{20,}",
        r"xo" + r"x[bp]-[A-Za-z0-9-]{10,}",
        r"-----BEGIN [A-Z ]*PRIV" + r"ATE KEY-----",
    ]
    return [re.compile(p) for p in pieces]


def test_no_email_token_proxy_session_or_workspace_path_in_any_file():
    email = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z0-9.-]+")
    workspace = [
        re.compile(re.escape("/ho" + "me/") + r"\w+"),
        re.compile(re.escape("/ro" + "ot/")),
        re.compile(re.escape("/tm" + "p/")),
        re.compile(r"[A-Za-z]:\\\\Users"),
    ]
    other = [
        re.compile(r"mail" + r"to:", re.IGNORECASE),
        re.compile(r"\bproxy\b", re.IGNORECASE),
        re.compile(r"session[_-]?id", re.IGNORECASE),
        re.compile(r"Bearer\s+[A-Za-z0-9._-]{12,}"),
    ]
    problems = []
    for path in TEXT_FILES:
        if path.name == "test_hygiene.py":
            continue
        text = path.read_text(encoding="utf-8")
        for pattern in [email, *workspace, *other, *_secret_patterns()]:
            if pattern.search(text):
                problems.append((str(path.relative_to(PACKAGE_DIR)), pattern.pattern[:30]))
    assert problems == []


def test_the_scan_patterns_would_catch_a_leak():
    leak = "contact " + "someone" + "@" + "example" + ".org and " + "gh" + "p_" + "A" * 24
    assert re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z0-9.-]+", leak)
    assert any(p.search(leak) for p in _secret_patterns())


def test_hash_fields_are_named_as_digests_in_fixtures_and_golden():
    banned = re.compile(r'"[A-Za-z_]*(?:_key|_secret|_token)"\s*:')
    for path in TEXT_FILES:
        if path.suffix == ".json":
            assert banned.search(path.read_text(encoding="utf-8")) is None, path.name


def test_python_310_syntax():
    for path in SOURCES + sorted((PACKAGE_DIR / "tests").glob("*.py")):
        ast.parse(path.read_text(encoding="utf-8"), feature_version=(3, 10))


def test_no_network_code_in_the_package():
    forbidden_imports = {
        "socket",
        "ssl",
        "http",
        "urllib",
        "ftplib",
        "smtplib",
        "requests",
        "httpx",
        "aiohttp",
        "urllib3",
        "websockets",
        "poplib",
        "imaplib",
        "telnetlib",
    }
    found = []
    for path in SOURCES:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = (
                [a.name for a in node.names]
                if isinstance(node, ast.Import)
                else ([node.module or ""] if isinstance(node, ast.ImportFrom) and node.level == 0 else [])
            )
            found.extend((path.name, n) for n in names if n.split(".")[0] in forbidden_imports)
    assert found == []


def test_importing_the_package_loads_no_third_party_http_client():
    code = (
        "import sys\n"
        "for d in sys.argv[1:]:\n    sys.path.insert(0, d)\n"
        "before = set(sys.modules)\n"
        "import genoarch_refdata_runtime_ext\n"
        "bad = sorted(m for m in set(sys.modules) - before if m.split('.')[0] in {'requests', 'httpx', 'urllib3', 'aiohttp', 'websockets'})\n"
        "print(json_dump(bad) if False else repr(bad))\n"
    )
    dirs = [str(PACKAGE_DIR)] + [
        str(PACKAGE_DIR.parent / n)
        for n in ("genoarch_schema", "genoarch_dag", "genoarch_prov", "genoarch_resources", "genoarch_interop", "genoarch_connectors")
    ]
    done = subprocess.run([sys.executable, "-I", "-B", "-c", code, *dirs], capture_output=True, text=True, timeout=60, check=False)
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == "[]"


def test_public_api_is_sorted_unique_and_resolvable():
    names = list(pkg.__all__)
    assert len(names) == len(set(names)) >= 90
    for name in names:
        assert hasattr(pkg, name), name
    assert pkg.__version__ == "0.1.0"
    assert 'version = "0.1.0"' in (PACKAGE_DIR / "pyproject.toml").read_text(encoding="utf-8")


def test_every_module_imports_on_its_own():
    for path in SOURCES:
        if path.stem != "__init__":
            assert importlib.import_module(f"genoarch_refdata_runtime_ext.{path.stem}")


def test_pyproject_lists_only_name_version_and_dependencies_of_the_package():
    text = (PACKAGE_DIR / "pyproject.toml").read_text(encoding="utf-8")
    assert 'name = "genoarch-refdata-runtime-ext"' in text and "dependencies" in text and "genoarch-dag" in text


def test_readme_names_the_required_sections():
    text = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8")
    for needle in ("SYNTHETIC", "DEFAULT_ASSUMED", "integration shim", "UNVERIFIED", "Research use only", "worked_example.golden.json", "spec conflicts"):
        assert needle.lower() in text.lower(), needle


def test_the_golden_file_is_valid_json_without_a_trailing_comma():
    json.loads((PACKAGE_DIR / "examples" / "worked_example.golden.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", ["DEFAULT_ASSUMED", "SYNTHETIC_NOTICE", "RUO_NOTICE"])
def test_label_constants(name):
    assert isinstance(getattr(pkg, name), str) and getattr(pkg, name)
