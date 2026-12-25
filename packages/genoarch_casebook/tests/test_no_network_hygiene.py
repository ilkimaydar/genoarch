"""No network, no personal identifier, no secret-shaped field: static and runtime checks over the package."""

from __future__ import annotations

import ast
import json
import os
import re
import socket
import subprocess
import sys

import pytest
from genoarch_casebook import HypothesisEntry, KeyParts, OutcomeEntry
from genoarch_casebook.worked_example import SYNTHETIC_HEADER, read_json

from .helpers import PACKAGE_DIR

NETWORK_MODULES = ("socket", "ssl", "http", "urllib", "requests", "httpx", "aiohttp", "ftplib", "smtplib", "telnetlib", "xmlrpc", "asyncio", "webbrowser")
SOURCE_FILES = sorted((PACKAGE_DIR / "genoarch_casebook").glob("*.py"))
TEXT_SUFFIXES = {".py", ".json", ".jsonl", ".md", ".txt", ".csv", ".toml"}
SKIP_DIRS = {"__pycache__", ".hypothesis", ".pytest_cache"}


def package_text_files():
    for path in sorted(PACKAGE_DIR.rglob("*")):
        if path.is_file() and path.suffix in TEXT_SUFFIXES and not SKIP_DIRS & set(path.parts):
            yield path


# ---------------------------------------------------------------- no network


def test_no_source_file_imports_a_network_module():
    for path in SOURCE_FILES:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            names = [alias.name for alias in node.names] if isinstance(node, ast.Import) else [node.module or ""] if isinstance(node, ast.ImportFrom) else []
            for name in names:
                assert name.split(".")[0] not in NETWORK_MODULES, f"{path.name} imports {name}"


def test_importing_the_library_loads_no_network_module_that_its_dependencies_did_not_already_load():
    """Fresh interpreter: import the dependencies first, then the library, and compare the module sets (the dependencies may load some themselves)."""
    script = (
        "import sys\n"
        f"sys.path[:0] = {[str(PACKAGE_DIR), *(str(PACKAGE_DIR.parent / name) for name in ('genoarch_prov', 'genoarch_dag', 'genoarch_schema'))]!r}\n"
        "import pydantic, genoarch_schema, genoarch_prov, genoarch_dag\n"
        "before = set(sys.modules)\n"
        "import genoarch_casebook\n"
        "new = sorted(set(sys.modules) - before)\n"
        f"print(sorted(name for name in new if name.split('.')[0] in {NETWORK_MODULES!r}))\n"
        "print(len(new))\n"
    )
    done = subprocess.run([sys.executable, "-I", "-c", script], capture_output=True, text=True, timeout=120, check=True)
    lines = done.stdout.strip().splitlines()
    assert lines[0] == "[]", f"the library itself loaded network modules: {lines[0]}"
    assert int(lines[1]) > 0  # the library did import something new, so the comparison is not empty


@pytest.mark.skipif(os.environ.get("GENOARCH_ALLOW_NETWORK") == "1", reason="the environment lifts the network guard")
def test_the_guard_refuses_connections_and_name_lookups():
    with pytest.raises(OSError, match="refuse network access"):
        socket.create_connection(("127.0.0.1", 9), timeout=0.1)
    with pytest.raises(OSError, match="refuse network access"):
        socket.getaddrinfo("localhost", 80)
    with pytest.raises(OSError, match="refuse network access"):
        socket.socket(socket.AF_INET, socket.SOCK_STREAM).connect(("127.0.0.1", 9))


def test_the_whole_demo_runs_with_the_guard_on():
    from genoarch_casebook.worked_example import run_demo

    assert len(run_demo()["lines"]) == 11  # every test runs with connections refused, so this proves the example needs none


def test_no_clock_or_random_source_is_read_by_the_library_code():
    banned = re.compile(r"\b(time\.time|datetime\.now|datetime\.utcnow|date\.today|uuid\.uuid[14]|os\.urandom|secrets\.)\b")
    allowed_random = {"evaluate.py"}  # a seeded random.Random(seed) is the only use: the seed is a parameter
    for path in SOURCE_FILES:
        text = path.read_text(encoding="utf-8")
        assert not banned.search(text), path.name
        if path.name not in allowed_random:
            assert "import random" not in text and "random." not in text, path.name
    evaluate = (PACKAGE_DIR / "genoarch_casebook" / "evaluate.py").read_text(encoding="utf-8")
    assert "random.Random(seed)" in evaluate and re.search(r"random\.(random|shuffle|choice)\(", evaluate) is None


# ---------------------------------------------------------------- hygiene


def test_no_email_address_token_or_private_key_in_any_package_file():
    email = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
    shapes = (
        r"-----BEGIN[ A-Z0-9_-]{0,40}PRIVATE KEY",
        r"\b(?:ghp|gho|ghu|ghs|ghr)_[0-9A-Za-z]{36}\b",
        r"\bxox[baprs]-[0-9A-Za-z-]{10,}",
        r"\bAKIA[A-Z2-7]{16}\b",
        r"\bhf_[A-Za-z0-9]{34}\b",
    )
    other = re.compile("|".join(shapes))
    for path in package_text_files():
        text = path.read_text(encoding="utf-8", errors="replace")
        assert not email.search(text), f"an email-like string in {path.relative_to(PACKAGE_DIR)}"
        assert not other.search(text), f"a token-like string in {path.relative_to(PACKAGE_DIR)}"


def secret_shaped_fields(tree, path="$"):
    """Fields whose name carries a secret-like word and whose value is a long string: what the repository secret scan flags."""
    word = re.compile(r"(?i)(access|auth|api|credential|creds|key|passw(?:or)?d|secret|token)")
    found = []
    if isinstance(tree, dict):
        for key, value in tree.items():
            if isinstance(value, str) and len(value) >= 10 and word.search(key):
                found.append(f"{path}.{key}")
            found.extend(secret_shaped_fields(value, f"{path}.{key}"))
    elif isinstance(tree, list):
        for index, item in enumerate(tree):
            found.extend(secret_shaped_fields(item, f"{path}[{index}]"))
    return found


def test_no_json_file_has_a_secret_shaped_field_and_the_key_is_serialised_as_a_hash():
    for path in package_text_files():
        if path.suffix == ".json":
            assert secret_shaped_fields(json.loads(path.read_text(encoding="utf-8"))) == [], path.name
        if path.suffix == ".jsonl":
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                assert secret_shaped_fields(json.loads(line)) == [], f"{path.name}:{number}"
    for model in (HypothesisEntry, OutcomeEntry):
        assert "hypothesis_key" not in model.model_fields
    assert "hypothesis_hash" in HypothesisEntry.model_fields and "hypothesis_hash" in OutcomeEntry.model_fields
    assert not any(re.search(r"(?i)(key|secret|token|password)$", name) for model in (HypothesisEntry, OutcomeEntry, KeyParts) for name in model.model_fields)


def test_every_synthetic_input_and_golden_json_says_so():
    for path in sorted((PACKAGE_DIR / "examples").glob("*.json")):
        raw = read_json(path)
        assert SYNTHETIC_HEADER in (raw.get("_header", ""), raw.get("_label", "")[: len(SYNTHETIC_HEADER)]), path.name
    for path in sorted((PACKAGE_DIR / "examples" / "golden").glob("*.json")):
        assert read_json(path)["_label"].startswith(SYNTHETIC_HEADER), path.name


def test_no_real_looking_identifiers_in_the_examples():
    """Invented ids only: no MRN-like, NHS-like or long digit runs in any example or golden file."""
    from genoarch_schema import identifier_shape

    for path in sorted((PACKAGE_DIR / "examples").rglob("*.json")):
        for string in strings_of(read_json(path)):
            assert identifier_shape(string, digit_runs=False, phone=False) is None, f"{path.name}: an identifier-shaped string"


def strings_of(tree):
    if isinstance(tree, str):
        yield tree
    elif isinstance(tree, dict):
        for key, value in tree.items():
            yield str(key)
            yield from strings_of(value)
    elif isinstance(tree, list):
        for item in tree:
            yield from strings_of(item)


def test_package_files_are_python_3_10_syntax():
    for path in SOURCE_FILES + sorted((PACKAGE_DIR / "tests").glob("*.py")) + [PACKAGE_DIR / "conftest.py"]:
        ast.parse(path.read_text(encoding="utf-8"), filename=str(path), feature_version=(3, 10))


def sibling_imports():
    """The genoarch_* packages (other than this one) that the library imports, found from the syntax trees."""
    found = set()
    for path in SOURCE_FILES:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = [alias.name for alias in node.names] if isinstance(node, ast.Import) else [node.module or ""] if isinstance(node, ast.ImportFrom) else []
            found.update(name.split(".")[0] for name in names if name.startswith("genoarch_") and name.split(".")[0] != "genoarch_casebook")
    return found


def test_pyproject_names_the_package_version_and_declares_every_package_the_library_imports():
    text = (PACKAGE_DIR / "pyproject.toml").read_text(encoding="utf-8")
    assert 'name = "genoarch-casebook"' in text and 'version = "0.1.0"' in text
    declared = re.search(r"^dependencies = \[(.*?)\]", text, flags=re.S | re.M).group(1)
    names = {re.match(r"[A-Za-z0-9_.-]+", item.strip().strip('"')).group(0) for item in declared.split(",") if item.strip().strip('"')}
    assert sibling_imports() == {"genoarch_dag", "genoarch_prov", "genoarch_schema"}  # the three siblings the library composes (README, install)
    assert names == {"pydantic"} | {name.replace("_", "-") for name in sibling_imports()}
    assert "pydantic>=2.5" in declared  # the repository's own floor, kept
    from genoarch_casebook import __version__

    assert __version__ == "0.1.0"
