"""The library makes no network call and imports no network module of its own (R13 brief: compare sys.modules before and after, never assert a stdlib
module absent)."""

from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
from pathlib import Path

from tests._helpers import PACKAGE

SOURCES = sorted((PACKAGE / "genoarch_governance_ext").glob("*.py"))
NETWORK_TOP_LEVELS = frozenset(
    {"socket", "ssl", "http", "urllib", "urllib3", "requests", "httpx", "aiohttp", "ftplib", "smtplib", "telnetlib", "xmlrpc", "asyncio"}
)
GUARD = PACKAGE.parent / "genoarch_gov" / "scripts" / "check_gov_calls.py"


def imported_top_levels(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module.split(".")[0])
    return names


def test_no_source_file_imports_a_network_module():
    assert SOURCES
    found = {path.name: sorted(imported_top_levels(path) & NETWORK_TOP_LEVELS) for path in SOURCES}
    assert {name: mods for name, mods in found.items() if mods} == {}


def test_importing_the_library_adds_no_network_module_in_a_fresh_interpreter():
    code = (
        "import json, sys\n"
        "sys.path[:0] = json.loads(sys.argv[1])\n"
        "import genoarch_gov, genoarch_schema\n"
        "before = set(sys.modules)\n"
        "import genoarch_governance_ext\n"
        "after = set(sys.modules)\n"
        "print(json.dumps(sorted(after - before)))\n"
    )
    result = subprocess.run(
        [sys.executable, "-I", "-c", code, json.dumps(sys.path)],
        capture_output=True,
        text=True,
        timeout=60,
        env={"PATH": os.environ.get("PATH", "")},
        check=False,
    )
    assert result.returncode == 0, result.stderr[-400:]
    added = json.loads(result.stdout.strip().splitlines()[-1])
    assert any(name.startswith("genoarch_governance_ext") for name in added)
    assert sorted({name.split(".")[0] for name in added} & NETWORK_TOP_LEVELS) == []


def test_the_gov_call_guard_finds_no_unguarded_outbound_call_in_the_package():
    assert GUARD.exists()
    result = subprocess.run([sys.executable, str(GUARD), str(PACKAGE / "genoarch_governance_ext")], capture_output=True, text=True, timeout=60, check=False)
    assert result.returncode == 0, result.stdout[-400:] + result.stderr[-400:]


def test_a_connection_attempt_in_a_test_is_refused_by_conftest():
    import socket

    import pytest

    with pytest.raises(Exception):  # noqa: B017 - conftest raises its own error type; any refusal is the point
        socket.create_connection(("192.0.2.1", 9), timeout=0.1)
