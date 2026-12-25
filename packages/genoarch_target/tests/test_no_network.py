"""No network, no subprocess, no clock reads and no environment reads inside the library. Proved three ways: the test run refuses sockets, the
library's imports are listed,
and a fresh interpreter that ran the step added no network module (a before and after comparison; the dependencies' own imports do not count)."""

from __future__ import annotations

import ast
import json
import socket
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

PACKAGE_DIR = Path(__file__).resolve().parent.parent
LIBRARY = PACKAGE_DIR / "genoarch_target"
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
SIBLINGS = {"genoarch_schema", "genoarch_prov", "genoarch_resources"}
ALLOWED_THIRD_PARTY = {"pydantic"} | SIBLINGS | {"genoarch_target"}


def imported_module_paths(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(item.name for item in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            found.add(node.module)
    return found


def imported_modules(path: Path) -> set[str]:
    return {name.split(".")[0] for name in imported_module_paths(path)}


def test_the_test_run_itself_refuses_outgoing_connections():
    with pytest.raises(OSError, match="refuse network"):
        socket.create_connection(("host.invalid", 80))
    with pytest.raises(OSError, match="refuse network"):
        socket.getaddrinfo("host.invalid", 80)


def test_no_library_module_imports_a_network_or_process_module():
    for path in sorted(LIBRARY.glob("*.py")):
        assert not imported_modules(path) & FORBIDDEN_MODULES, (path.name, imported_modules(path) & FORBIDDEN_MODULES)


def test_the_library_depends_on_pydantic_and_the_named_sibling_packages_only():
    stdlib = set(sys.stdlib_module_names) if hasattr(sys, "stdlib_module_names") else None
    for path in sorted(LIBRARY.glob("*.py")):
        for name in imported_modules(path):
            if name == "__future__" or name in ALLOWED_THIRD_PARTY:
                continue
            assert stdlib is None or name in stdlib, (path.name, name)


def test_no_library_module_reads_the_environment_or_the_wall_clock_or_a_random_source():
    for path in sorted(LIBRARY.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        assert "os.environ" not in text and "getenv" not in text, path.name
        for token in ("datetime.now", "time.time", "utcnow", "date.today", "import random", "uuid4", "secrets."):
            assert token not in text, (path.name, token)


def test_the_only_network_door_is_a_checker_of_a_log_written_by_somebody_else():
    text = (LIBRARY / "resources.py").read_text(encoding="utf-8")
    assert "def check_egress" in text and "urlopen" not in text and "connect(" not in text


def _fresh_interpreter_added_modules(extra_line: str = "") -> list[str]:
    """Forbidden modules that the library added in a fresh interpreter, beyond what its own dependencies had already loaded (Python 3.12 loads socket
    and urllib while
    importing pydantic; Python 3.13 does not, so a plain check would pass on one and fail on the other for reasons that are not this library's)."""
    dependencies = sorted({name for path in LIBRARY.glob("*.py") for name in imported_module_paths(path) if not name.startswith("genoarch_target")})
    code = textwrap.dedent(
        """
        import importlib, json, sys
        sys.path[:0] = [%r, %r, %r, %r]
        for name in %r:
            importlib.import_module(name)
        before = set(sys.modules)
        import genoarch_target
        from genoarch_target.assess import assess_bundle
        from genoarch_target.models import CaseBundle
        from genoarch_target.cli import dump
        bundle = CaseBundle.model_validate(json.load(open(%r)))
        dump([a.output for a in assess_bundle(bundle)])
        %s
        added = sorted((set(sys.modules) - before) & %r)
        print(json.dumps(added))
        """
    ) % (
        str(PACKAGE_DIR),
        str(PACKAGE_DIR.parent / "genoarch_schema"),
        str(PACKAGE_DIR.parent / "genoarch_prov"),
        str(PACKAGE_DIR.parent / "genoarch_resources"),
        dependencies,
        str(PACKAGE_DIR / "examples" / "worked_example.synthetic.json"),
        extra_line or "pass",
        FORBIDDEN_MODULES,
    )
    run = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stderr[-2000:]
    return json.loads(run.stdout.strip().splitlines()[-1])


def test_a_fresh_interpreter_that_ran_the_whole_example_has_loaded_no_network_module():
    assert _fresh_interpreter_added_modules() == []


def test_the_fresh_interpreter_check_can_fail():
    """Negative control: a network module imported after the baseline (ftplib is on the list and no dependency loads it) is reported."""
    assert "ftplib" in _fresh_interpreter_added_modules("import ftplib")
