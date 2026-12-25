"""No network, no process, no clock read and no environment read in the library, proved three ways: the test run refuses connections, the library's imports are
listed, and a fresh interpreter that ran every row added no network module (the before and after `sys.modules` comparison of genoarch_gov)."""

from __future__ import annotations

import ast
import json
import socket
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from .helpers import EXAMPLES, PACKAGE_DIR

LIBRARY = PACKAGE_DIR / "genoarch_curation"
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
SIBLINGS = {"genoarch_schema", "genoarch_interop", "genoarch_prov", "genoarch_resources"}


def imported_module_paths(path: Path) -> set:
    found = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found.update(item.name for item in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            found.add(node.module)
    return found


def imported_modules(path: Path) -> set:
    return {name.split(".")[0] for name in imported_module_paths(path)}


def test_the_test_run_itself_refuses_outgoing_connections():
    for call in (
        lambda: socket.create_connection(("host.invalid", 80)),
        lambda: socket.getaddrinfo("host.invalid", 80),
        lambda: socket.socket().connect(("host.invalid", 80)),
        lambda: socket.socket().connect_ex(("host.invalid", 80)),
    ):
        with pytest.raises(OSError, match="refuse network"):
            call()


def test_no_library_module_imports_a_network_or_process_module():
    for path in sorted(LIBRARY.glob("*.py")):
        assert not imported_modules(path) & FORBIDDEN_MODULES, (path.name, imported_modules(path) & FORBIDDEN_MODULES)


def test_the_library_imports_the_standard_library_and_the_four_named_siblings_only():
    stdlib = set(sys.stdlib_module_names)
    seen = set()
    for path in sorted(LIBRARY.glob("*.py")):
        for name in imported_modules(path):
            seen.add(name)
            assert name in stdlib or name in SIBLINGS or name == "genoarch_curation", (path.name, name)
    assert SIBLINGS <= seen, "composition by import: each named sibling is really used"
    assert not any(n.startswith("genoarch_") and n not in SIBLINGS | {"genoarch_curation"} for n in seen), "never import a package that does not exist"


def test_no_library_module_reads_the_environment_or_the_wall_clock_and_none_prints_or_opens_a_socket():
    for path in sorted(LIBRARY.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        for needle in (
            "os.environ",
            "getenv",
            "datetime.now",
            "time.time",
            "utcnow",
            "date.today",
            "urlopen",
            "input(",
            "eval(",
            "exec(",
            "pickle",
            "os.system",
        ):
            assert needle not in text, (path.name, needle)
        if path.name != "worked_example.py":
            assert "print(" not in text, path.name


class Counter:
    def __init__(self):
        self.calls = 0

    def __call__(self, *args, **kwargs):
        self.calls += 1
        raise OSError("counted")


def test_every_row_makes_no_connection_attempt(monkeypatch, tmp_path):
    counter = Counter()
    for owner, name in ((socket.socket, "connect"), (socket.socket, "connect_ex"), (socket, "create_connection"), (socket, "getaddrinfo")):
        monkeypatch.setattr(owner, name, counter)
    from genoarch_curation import worked_example

    text = worked_example.run(json.loads((EXAMPLES / "case_syn0420.synthetic.json").read_text(encoding="utf-8")))
    assert text.startswith("SYNTHETIC, not a real person") and counter.calls == 0


def _fresh_interpreter_added_modules(extra_line: str = "") -> list:
    """Forbidden modules that the library added in a fresh interpreter, beyond what its own dependencies had already loaded (Python 3.12 loads some of them as a
    side effect of importing pydantic or pathlib; 3.13 does not, so the proof is a difference and not an absolute list)."""
    dependencies = sorted({name for path in LIBRARY.glob("*.py") for name in imported_module_paths(path) if not name.startswith("genoarch_curation")})
    code = textwrap.dedent(
        """
        import importlib, json, sys
        sys.path[:0] = %r
        for name in %r:
            importlib.import_module(name)
        before = set(sys.modules)
        import genoarch_curation as cur
        from genoarch_curation import worked_example
        doc = json.load(open(%r))
        text = worked_example.run(doc)
        assert text.startswith("SYNTHETIC")
        %s
        added = sorted((set(sys.modules) - before) & %r)
        print(json.dumps(added))
        """
    ) % (
        [str(PACKAGE_DIR)] + [str(PACKAGE_DIR.parent / name) for name in sorted(SIBLINGS)],
        dependencies,
        str(EXAMPLES / "case_syn0420.synthetic.json"),
        extra_line or "pass",
        FORBIDDEN_MODULES,
    )
    run = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stderr[-2000:]
    return json.loads(run.stdout.strip().splitlines()[-1])


def test_a_fresh_interpreter_that_ran_every_row_has_loaded_no_network_module():
    assert _fresh_interpreter_added_modules() == []


def test_the_fresh_interpreter_check_can_fail():
    """Negative control: a forbidden module imported after the baseline (ftplib is on the list and no dependency loads it) is reported."""
    assert "ftplib" in _fresh_interpreter_added_modules("import ftplib")
