"""No network, no subprocess and no clock or environment read in the library: proved by the import list, by a fresh interpreter that compares its loaded modules
before and after the library runs both examples, and by counting connection attempts during a full run (pattern of `genoarch_gov/tests/test_no_network.py`)."""

import ast
import json
import socket
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
from genoarch_compounds.cli import compute_s11
from genoarch_compounds.treatment_reports import ReportsInput, build_reading_list

from .helpers import PACKAGE_DIR, reports_doc, s11_doc

LIBRARY = PACKAGE_DIR / "genoarch_compounds"
FORBIDDEN_MODULES = {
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
    "imaplib",
    "poplib",
    "xmlrpc",
    "subprocess",
    "asyncio",
    "multiprocessing",
    "webbrowser",
    "socketserver",
    "select",
    "selectors",
    "ctypes",
    "pty",
    "shlex",
}
ALLOWED_THIRD_PARTY = {"pydantic"}
SIBLINGS = {"genoarch_schema", "genoarch_prov", "genoarch_connectors", "genoarch_gov", "genoarch_resources"}


def imported_modules(path: Path) -> set:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(item.name.split(".")[0] for item in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            found.add(node.module.split(".")[0])
    return found


def library_files():
    return sorted(LIBRARY.rglob("*.py"))


def test_the_test_run_itself_refuses_outgoing_connections():
    with pytest.raises(OSError, match="refuse network"):
        socket.create_connection(("host.invalid", 80))
    with pytest.raises(OSError, match="refuse network"):
        socket.getaddrinfo("host.invalid", 80)
    with pytest.raises(OSError, match="refuse network"):
        socket.socket().connect(("host.invalid", 80))


def test_no_library_module_imports_a_network_or_process_module():
    for path in library_files():
        assert not imported_modules(path) & FORBIDDEN_MODULES, (path.name, imported_modules(path) & FORBIDDEN_MODULES)


def test_the_library_imports_the_standard_library_pydantic_and_named_siblings_only():
    stdlib = set(sys.stdlib_module_names) if hasattr(sys, "stdlib_module_names") else None
    for path in library_files():
        for name in imported_modules(path):
            if name in ("genoarch_compounds", "__future__") or name in ALLOWED_THIRD_PARTY or name in SIBLINGS:
                continue
            assert stdlib is None or name in stdlib, (path.name, name)


def test_no_library_module_reads_the_environment_or_the_wall_clock():
    for path in library_files():
        text = path.read_text(encoding="utf-8")
        for needle in ("os.environ", "getenv", "datetime.now", "date.today", "time.time", "utcnow", "time.sleep", "random."):
            assert needle not in text, (path.name, needle)


def test_a_full_run_of_both_examples_makes_no_connection_attempt(monkeypatch):
    calls = []

    def counted(*args, **kwargs):
        calls.append(args)
        raise OSError("counted")

    for owner, name in ((socket.socket, "connect"), (socket.socket, "connect_ex"), (socket, "create_connection"), (socket, "getaddrinfo")):
        monkeypatch.setattr(owner, name, counted)
    compute_s11(s11_doc())
    build_reading_list(ReportsInput.model_validate(reports_doc()["input"]))
    assert calls == []


def test_a_fresh_interpreter_loads_no_network_module_because_of_the_library():
    siblings = sorted(str(PACKAGE_DIR.parent / name) for name in SIBLINGS)
    code = textwrap.dedent(
        """
        import importlib, json, sys
        sys.path[:0] = %r + [%r]
        for name in ("pydantic", "genoarch_schema", "genoarch_prov", "genoarch_connectors", "genoarch_gov", "genoarch_resources"):
            importlib.import_module(name)
        before = set(sys.modules)
        from genoarch_compounds.cli import compute_s11
        from genoarch_compounds.treatment_reports import ReportsInput, build_reading_list
        s11 = json.load(open(%r, encoding="utf-8"))
        reports = json.load(open(%r, encoding="utf-8"))
        compute_s11(s11)
        build_reading_list(ReportsInput.model_validate(reports["input"]))
        added = sorted(m for m in set(sys.modules) - before if m.split(".")[0] in %r)
        print(json.dumps(added))
        """
    ) % (
        siblings,
        str(PACKAGE_DIR),
        str(PACKAGE_DIR / "examples" / "s11_case.synthetic.json"),
        str(PACKAGE_DIR / "examples" / "reports_11e.synthetic.json"),
        sorted(FORBIDDEN_MODULES),
    )
    done = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=60, check=False)
    assert done.returncode == 0, done.stderr[-600:]
    assert json.loads(done.stdout.strip().splitlines()[-1]) == []
