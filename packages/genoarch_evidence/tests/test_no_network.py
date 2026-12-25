"""No network, no subprocess and no clock in the library: the test run refuses connections, the imports are listed, and a fresh interpreter loads no
network module that importing the library's own dependencies would not load anyway (compared before and after, as on Python 3.12 and 3.13)."""

from __future__ import annotations

import ast
import json
import socket
import subprocess
import sys
import textwrap

import pytest

from ._helpers import PACKAGE_DIR

LIBRARY = PACKAGE_DIR / "genoarch_evidence"
FORBIDDEN = {
    "socket",
    "ssl",
    "http",
    "urllib",
    "urllib3",
    "requests",
    "httpx",
    "aiohttp",
    "ftplib",
    "smtplib",
    "telnetlib",
    "xmlrpc",
    "subprocess",
    "asyncio",
    "multiprocessing",
    "webbrowser",
    "socketserver",
    "select",
    "selectors",
    "ctypes",
    "shlex",
    "random",
    "time",
    "datetime",
    "secrets",
    "uuid",
}
ALLOWED_THIRD_PARTY = {"pydantic", "genoarch_schema", "genoarch_interop", "genoarch_prov"}


def imported(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(item.name.split(".")[0] for item in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            found.add(node.module.split(".")[0])
    return found


def test_the_test_run_refuses_outgoing_connections():
    with pytest.raises(OSError, match="refuse network"):
        socket.create_connection(("host.invalid", 80))
    with pytest.raises(OSError, match="refuse network"):
        socket.getaddrinfo("host.invalid", 80)


def test_the_library_imports_no_network_clock_or_random_module():
    seen = set()
    for path in sorted(LIBRARY.glob("*.py")):
        modules = imported(path) - {"__future__"}
        assert not modules & FORBIDDEN, (path.name, modules & FORBIDDEN)
        seen |= modules
    stdlib = set(sys.stdlib_module_names) if hasattr(sys, "stdlib_module_names") else None
    third = {m for m in seen if stdlib is not None and m not in stdlib}
    assert third <= ALLOWED_THIRD_PARTY | {"genoarch_evidence"} and "pydantic" in third


def test_a_fresh_interpreter_gains_no_network_module_from_importing_and_running_the_library():
    paths = [str(PACKAGE_DIR.parent / n) for n in ("genoarch_schema", "genoarch_interop", "genoarch_prov", "genoarch_evidence")]
    code = textwrap.dedent("""
        import json, sys
        sys.path[:0] = json.loads(sys.argv[1])
        names = ("socket", "ssl", "http", "urllib", "requests", "httpx", "subprocess", "asyncio", "multiprocessing", "ftplib", "smtplib")
        import pydantic, genoarch_schema, genoarch_interop, genoarch_prov  # the dependencies first: what they load is not ours
        before = {n for n in names if n in sys.modules}
        import genoarch_evidence as ge
        from genoarch_evidence.__main__ import load_input
        from pathlib import Path
        out = ge.assess(load_input(Path(sys.argv[2])))
        ge.to_stage_result(load_input(Path(sys.argv[2])), out)
        after = {n for n in names if n in sys.modules}
        print(json.dumps(sorted(after - before)))
    """)
    done = subprocess.run(
        [sys.executable, "-I", "-c", code, json.dumps(paths), str(PACKAGE_DIR / "examples" / "example_input.synthetic.json")],
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(done.stdout) == []


def test_no_environment_variable_is_read_by_the_library():
    for path in sorted(LIBRARY.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        assert "os.environ" not in text and "getenv" not in text and "import os" not in text, path.name
