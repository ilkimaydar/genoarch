"""No network, no process, no clock and no environment in the library: proved four ways (the run refuses connections, the imports are listed, a fresh
interpreter is compared before and after importing the library, and the worked example makes no connection attempt)."""
from __future__ import annotations

import ast
import json
import socket
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
from handoff_chain_helpers import load

PACKAGE_DIR = Path(__file__).resolve().parent.parent
LIBRARY = PACKAGE_DIR / "genoarch_handoff_chain"
FORBIDDEN_MODULES = {
    "socket", "ssl", "http", "urllib", "urllib3", "requests", "httpx", "aiohttp", "ftplib", "smtplib", "telnetlib", "imaplib", "poplib", "xmlrpc", "subprocess",
    "asyncio", "multiprocessing", "webbrowser", "socketserver", "select", "selectors", "ctypes", "pty", "shlex",
}


def import_paths(path: Path) -> set[str]:
    found: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found.update(item.name for item in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            found.add(node.module)
    return found


def test_the_test_run_itself_refuses_outgoing_connections():
    calls = (
        lambda: socket.create_connection(("host.invalid", 80)), lambda: socket.getaddrinfo("host.invalid", 80),
        lambda: socket.socket().connect(("host.invalid", 80)),
    )
    for call in calls:
        with pytest.raises(OSError, match="refuse network"):
            call()


def test_no_library_module_imports_a_network_or_process_module():
    for path in sorted(LIBRARY.glob("*.py")):
        top = {name.split(".")[0] for name in import_paths(path)}
        assert not top & FORBIDDEN_MODULES, (path.name, top & FORBIDDEN_MODULES)


def test_no_library_module_reads_the_environment_or_the_clock():
    for path in sorted(LIBRARY.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        for needle in ("os.environ", "getenv", "datetime.now", "time.time", "utcnow", "date.today"):
            assert needle not in text, (path.name, needle)


def test_a_fresh_interpreter_loads_no_forbidden_module_because_of_the_library():
    """Python 3.12 loads socket, select, selectors and urllib as a side effect of importing pydantic and pathlib, so the proof is a difference: import what the
    library names, take the module list, import the library and run the worked example, and list what the library itself added."""
    dependencies = sorted({name for path in LIBRARY.glob("*.py") for name in import_paths(path) if not name.startswith(("genoarch_handoff_chain", "."))})
    data_path = PACKAGE_DIR / "examples" / "chain_input.synthetic.json"
    code = textwrap.dedent(
        """
        import importlib, json, sys
        sys.path[:0] = %r
        for name in %r:
            importlib.import_module(name)
        before = set(sys.modules)
        import genoarch_handoff_chain
        from genoarch_handoff_chain.example import render, run_example
        render(run_example(json.load(open(%r))))
        added = sorted((set(sys.modules) - before) & %r)
        print(json.dumps(added))
        """
    ) % (list(sys.path), dependencies, str(data_path), FORBIDDEN_MODULES)
    done = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=80)
    assert done.returncode == 0, done.stderr[-400:]
    assert json.loads(done.stdout.strip().splitlines()[-1]) == []


def test_the_worked_example_makes_no_connection_attempt(monkeypatch):
    calls: list[str] = []

    def count(*args, **kwargs):
        calls.append("attempt")
        raise OSError("counted")

    for owner, name in ((socket.socket, "connect"), (socket.socket, "connect_ex"), (socket, "create_connection"), (socket, "getaddrinfo")):
        monkeypatch.setattr(owner, name, count)
    from genoarch_handoff_chain.example import run_example

    run_example(json.loads((PACKAGE_DIR / "examples" / "chain_input.synthetic.json").read_text(encoding="utf-8")))
    assert calls == [] and load("s03_output.synthetic.json")
