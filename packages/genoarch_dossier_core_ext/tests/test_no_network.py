"""No network, no subprocess in the library, no clock reads: proved four ways (the test run refuses connections, the library's imports are listed,
the worked example makes no connection attempt, and a fresh interpreter shows which network modules the library itself added)."""

from __future__ import annotations

import ast
import json
import socket
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
from genoarch_dossier_core_ext.assumptions import DEFAULTS
from genoarch_dossier_core_ext.example import run_example

from ._support import PACKAGES, PKG, case

LIBRARY = PKG / "genoarch_dossier_core_ext"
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
}
SIBLINGS = (
    "genoarch_translation",
    "genoarch_schema",
    "genoarch_prov",
    "genoarch_resources",
    "genoarch_connectors",
    "genoarch_routing",
    "genoarch_gov",
    "genoarch_interop",
)


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(item.name for item in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.add(node.module)
    return names


def test_the_test_run_itself_refuses_outgoing_connections():
    with pytest.raises(OSError, match="refuse network"):
        socket.create_connection(("host.invalid", 80))
    with pytest.raises(OSError, match="refuse network"):
        socket.getaddrinfo("host.invalid", 80)
    with pytest.raises(OSError, match="refuse network"):
        socket.socket().connect(("host.invalid", 80))


def test_no_library_module_imports_a_network_or_process_module():
    for path in sorted(LIBRARY.glob("*.py")):
        roots = {name.split(".")[0] for name in _imports(path)}
        assert not roots & FORBIDDEN_MODULES, (path.name, roots & FORBIDDEN_MODULES)


def test_the_library_reads_neither_the_environment_nor_the_wall_clock():
    for path in sorted(LIBRARY.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        for needle in ("os.environ", "getenv", "datetime.now", "time.time(", "utcnow", "date.today", "random."):
            assert needle not in text, (path.name, needle)


def test_the_live_origin_is_never_a_default_anywhere():
    # the only host name in the library is the registry address that the specification names; the default transport refuses (see test_ctgov)
    for path in sorted(LIBRARY.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        assert "GENOARCH_ALLOW_NETWORK" not in text or path.name == "ctgov.py", path.name


class _Counter:
    def __init__(self) -> None:
        self.calls = 0

    def __call__(self, *args, **kwargs):
        self.calls += 1
        raise OSError("counted")


def test_the_worked_example_makes_no_connection_attempt(monkeypatch):
    counter = _Counter()
    for owner, name in ((socket.socket, "connect"), (socket.socket, "connect_ex"), (socket, "create_connection"), (socket, "getaddrinfo")):
        monkeypatch.setattr(owner, name, counter)
    summary = run_example(case(), PACKAGES, DEFAULTS)
    assert summary["part_b_assembly"]["ctgov"]["status"] and counter.calls == 0


def _added_by_the_library() -> list[str]:
    """Network modules that the library itself added in a fresh interpreter, beyond what its own dependencies had already loaded.

    Python 3.12 loads socket, select, selectors and urllib as a side effect of importing pydantic and pathlib, Python 3.13 does not, so the proof is a
    difference: import every dependency first, take the module list, then import the library, run the example, and list what the library added.
    """
    dependencies = sorted({name for path in LIBRARY.glob("*.py") for name in _imports(path) if not name.startswith("genoarch_dossier_core_ext")})
    paths = [str(PACKAGES / name) for name in SIBLINGS] + [str(PKG)]
    code = textwrap.dedent(
        """
        import importlib, json, sys
        sys.path[:0] = json.loads(%r)
        for name in json.loads(%r):
            importlib.import_module(name)
        before = set(sys.modules)
        import genoarch_dossier_core_ext.example as ex
        from pathlib import Path
        summary = ex.run_example(json.loads(Path(%r).read_text(encoding="utf-8")), Path(%r))
        assert summary["package"] == "genoarch_dossier_core_ext"
        forbidden = set(json.loads(%r))
        print(json.dumps(sorted(m for m in set(sys.modules) - before if m.split(".")[0] in forbidden)))
        """
    ) % (
        json.dumps(paths),
        json.dumps(dependencies),
        str(PKG / "examples" / "core_ext_case.synthetic.json"),
        str(PACKAGES),
        json.dumps(sorted(FORBIDDEN_MODULES)),
    )
    done = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stderr[-800:]
    return json.loads(done.stdout.strip().splitlines()[-1])


def test_a_fresh_interpreter_shows_that_the_library_added_no_network_module():
    assert _added_by_the_library() == []
