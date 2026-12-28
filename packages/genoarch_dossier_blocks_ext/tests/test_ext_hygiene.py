"""Hygiene: synthetic notices, no workspace path, no email address, no proxy host or token, no network at import (R13 brief items 6 and 7;
R12 brief item 3; skill udp-identifier-hygiene). Scanner patterns are built from fragments so that this file does not match itself."""

import ast
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

PACKAGE_DIR = Path(__file__).resolve().parents[1]
SOURCE_DIR = PACKAGE_DIR / "genoarch_dossier_blocks_ext"
NOTICE = "SYNTHETIC, not a real person"
TEXT_SUFFIXES = {".py", ".md", ".json", ".tsv", ".txt", ".toml"}

PATH_NEEDLES = ("/home/" + "claude", "/ro" + "ot/", "/tm" + "p/", "/Us" + "ers/", "C:" + "\\\\")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+" + "@" + r"[A-Za-z0-9-]+\.[A-Za-z]{2,}")
PROXY_FRAGMENTS = ("idm." + "oclc", "ezp" + "roxy", "mail" + "to:", "sess" + "ionid", "JSESS" + "IONID")
# API-key prefixes of common services followed by 16 or more characters (the filing scan of the skill)
TOKEN = re.compile(r"(?:" + "|".join(("hf" + "_", "gh" + "p_", "sk" + "-", "AI" + "za")) + r")[A-Za-z0-9_-]{16,}")
NETWORK_MODULES = (
    "socket",
    "ssl",
    "http.client",
    "urllib.request",
    "httpx",
    "requests",
    "aiohttp",
    "ftplib",
    "smtplib",
    "imaplib",
    "poplib",
    "telnetlib",
    "xmlrpc.client",
)


def package_files():
    return [p for p in sorted(PACKAGE_DIR.rglob("*")) if p.is_file() and "__pycache__" not in p.parts and p.suffix in TEXT_SUFFIXES]


def test_the_package_has_files_to_scan():
    assert len(package_files()) >= 40


def test_no_file_holds_an_absolute_workspace_path():
    found = [(str(p.relative_to(PACKAGE_DIR)), needle) for p in package_files() for needle in PATH_NEEDLES if needle in p.read_text(encoding="utf-8")]
    assert found == []


def test_no_file_holds_an_email_address_a_proxy_host_a_session_marker_or_a_token():
    found = []
    for path in package_files():
        text = path.read_text(encoding="utf-8")
        name = str(path.relative_to(PACKAGE_DIR))
        if EMAIL.search(text):
            found.append((name, "email_pattern"))
        if TOKEN.search(text):
            found.append((name, "token_prefix"))
        found.extend((name, "proxy_or_session_fragment") for fragment in PROXY_FRAGMENTS if fragment.lower() in text.lower())
    assert found == []


def test_every_text_example_file_starts_with_the_synthetic_line():
    files = [p for p in sorted((PACKAGE_DIR / "examples" / "golden").iterdir()) if p.suffix in {".tsv", ".txt"}]
    assert len(files) == 5
    for path in files:
        assert path.read_text(encoding="utf-8").splitlines()[0] == NOTICE, path.name


def test_every_json_example_carries_the_synthetic_notice_field():
    files = sorted((PACKAGE_DIR / "examples").rglob("*.json"))
    assert len(files) == 10
    for path in files:
        assert json.loads(path.read_text(encoding="utf-8"))["synthetic_notice"] == NOTICE, path.name


def test_example_file_names_say_synthetic():
    assert all(".synthetic." in p.name or p.name == "acceptance_checks.txt" for p in (PACKAGE_DIR / "examples").rglob("*") if p.is_file())


def test_example_domains_are_reserved_ones():
    domains = set()
    for path in sorted((PACKAGE_DIR / "examples").rglob("*.json")):
        domains.update(re.findall(r"https?://([A-Za-z0-9.-]+)", path.read_text(encoding="utf-8")))
    assert domains and sorted(d for d in domains if not d.endswith(".invalid")) == []


def test_the_pyproject_holds_name_version_and_dependencies_only():
    text = (PACKAGE_DIR / "pyproject.toml").read_text(encoding="utf-8")
    assert 'name = "genoarch-dossier-blocks-ext"' in text and 'version = "0.1.0"' in text
    assert "[tool.ruff" not in text and "[tool.pytest" not in text and "dependencies" in text


def test_no_module_imports_a_network_library():
    imported = set()
    for path in sorted(SOURCE_DIR.glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                imported.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module)
    assert [name for name in sorted(imported) if name in NETWORK_MODULES or name.split(".")[0] in {"httpx", "requests", "aiohttp"}] == []


def test_the_clients_have_no_default_transport():
    import inspect

    from genoarch_dossier_blocks_ext import fetch_grants, fetch_outcomes

    for function in (fetch_outcomes, fetch_grants):
        parameter = inspect.signature(function).parameters["transport"]
        assert parameter.default is inspect.Parameter.empty, function.__name__


def test_the_test_fixture_refuses_a_connection():
    import socket

    with pytest.raises(OSError):
        socket.create_connection(("localhost", 9))


def test_importing_the_library_adds_no_network_module_in_a_fresh_interpreter():
    """Compare sys.modules before and after the import (3.12 loads socket with pydantic, 3.13 does not: never assert absence as a whole).

    The baseline already holds the sibling packages: genoarch_connectors imports urllib.request and http.client for its own live transport, which
    refuses unless GENOARCH_ALLOW_NETWORK=1 is set. This library must add nothing on top of that.
    """
    siblings = [
        str(PACKAGE_DIR.parent / name) for name in ("genoarch_translation", "genoarch_connectors", "genoarch_resources", "genoarch_prov", "genoarch_schema")
    ]
    script = (
        "import sys, json\n"
        "sys.path[:0] = json.loads(sys.argv[1])\n"
        "import pydantic, pathlib, json as _j, hashlib, datetime, re, argparse\n"
        "import genoarch_connectors, genoarch_translation, genoarch_resources, genoarch_prov, genoarch_schema\n"
        "before = set(sys.modules)\n"
        "import genoarch_dossier_blocks_ext\n"
        "added = sorted(set(sys.modules) - before)\n"
        "print(json.dumps([m for m in added if m in json.loads(sys.argv[2])]))\n"
    )
    done = subprocess.run(
        [sys.executable, "-c", script, json.dumps([str(PACKAGE_DIR), *siblings]), json.dumps(list(NETWORK_MODULES))],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert done.returncode == 0, done.stderr[-400:]
    assert json.loads(done.stdout.strip().splitlines()[-1]) == []
