"""No network, no subprocess, no clock and no environment reads in the library: the test run refuses connections, the library's imports are listed, and a
fresh interpreter that ran the whole pipeline has loaded no network module that its dependencies had not already loaded."""
from __future__ import annotations

import ast
import json
import socket
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
from genoarch_pedigree import run

from ._helpers import FIXTURES, syn_request

PACKAGE_DIR = Path(__file__).resolve().parent.parent
LIBRARY = PACKAGE_DIR / "genoarch_pedigree"
FORBIDDEN_MODULES = {
    "socket", "ssl", "http", "urllib", "urllib3", "requests", "httpx", "aiohttp", "ftplib", "smtplib", "telnetlib", "imaplib", "poplib", "xmlrpc",
    "subprocess", "asyncio", "multiprocessing", "webbrowser", "socketserver", "select", "selectors", "ctypes", "pty", "shlex", "os", "shutil", "tempfile",
}
ALLOWED_THIRD_PARTY = {"genoarch_schema", "genoarch_interop", "genoarch_prov"}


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


def test_the_test_run_itself_refuses_outgoing_connections() -> None:
    with pytest.raises(OSError, match="refuse network"):
        socket.create_connection(("host.invalid", 80))
    with pytest.raises(OSError, match="refuse network"):
        socket.getaddrinfo("host.invalid", 80)
    with pytest.raises(OSError, match="refuse network"):
        socket.socket().connect(("host.invalid", 80))


def test_no_library_module_imports_a_network_or_process_module() -> None:
    for path in sorted(LIBRARY.glob("*.py")):
        assert not imported_modules(path) & FORBIDDEN_MODULES, (path.name, imported_modules(path) & FORBIDDEN_MODULES)


def test_the_library_imports_the_standard_library_and_three_platform_packages_only() -> None:
    stdlib = set(sys.stdlib_module_names) if hasattr(sys, "stdlib_module_names") else None
    for path in sorted(LIBRARY.glob("*.py")):
        for name in imported_modules(path):
            if name in ("genoarch_pedigree", "__future__") or name in ALLOWED_THIRD_PARTY:
                continue
            assert stdlib is None or name in stdlib, (path.name, name)


def test_no_library_module_reads_the_environment_or_the_wall_clock() -> None:
    for path in sorted(LIBRARY.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        assert "os.environ" not in text and "getenv" not in text, path.name
        assert "datetime.now" not in text and "time.time" not in text and "utcnow" not in text and "time.sleep" not in text, path.name


def test_the_only_randomness_is_a_seeded_generator() -> None:
    users = [p.name for p in LIBRARY.glob("*.py") if "random" in imported_modules(p)]
    assert users == ["segregation.py"]
    text = (LIBRARY / "segregation.py").read_text(encoding="utf-8")
    assert "random.Random(" in text and "random.random(" not in text and "random.seed(" not in text and "SystemRandom" not in text


class Counter:
    def __init__(self) -> None:
        self.calls = 0

    def __call__(self, *args, **kwargs):
        self.calls += 1
        raise OSError("counted")


def test_a_full_run_makes_no_connection_attempt(monkeypatch) -> None:
    counter = Counter()
    for owner, name in ((socket.socket, "connect"), (socket.socket, "connect_ex"), (socket, "create_connection"), (socket, "getaddrinfo")):
        monkeypatch.setattr(owner, name, counter)
    run(syn_request())
    run(syn_request(), max_exact_patterns=1)
    assert counter.calls == 0


def _fresh_interpreter_added_modules(extra_line: str = "") -> list[str]:
    """Forbidden modules that the library added in a fresh interpreter, beyond what its own dependencies had already loaded.

    Python 3.12 loads socket, select, selectors and urllib as a side effect of importing pydantic and pathlib; Python 3.13 does not. A plain "no forbidden
    module is loaded" check passes on 3.13 and fails on 3.12 for reasons that are not this library's, so the proof is a difference: import every module the
    library names, take the module list, then import the library, run it on the example, and list what the library itself added.
    """
    dependencies = sorted({name for path in LIBRARY.glob("*.py") for name in imported_module_paths(path) if not name.startswith("genoarch_pedigree")})
    siblings = [str(PACKAGE_DIR.parent / name) for name in ("genoarch_prov", "genoarch_interop", "genoarch_schema")]
    code = textwrap.dedent(
        """
        import importlib, json, sys
        sys.path[:0] = %r + [%r]
        for name in %r:
            importlib.import_module(name)
        before = set(sys.modules)
        import genoarch_pedigree as g
        request = json.load(open(%r))
        out = g.run(request)
        out = g.run(request, max_exact_patterns=1)
        %s
        added = sorted((set(sys.modules) - before) & %r)
        print(json.dumps(added))
        """
    ) % (siblings, str(PACKAGE_DIR), dependencies, str(FIXTURES / "example_input.json"), extra_line or "pass", FORBIDDEN_MODULES)
    done = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stderr[-2000:]
    return json.loads(done.stdout.strip().splitlines()[-1])


def test_a_fresh_interpreter_that_ran_the_pipeline_has_loaded_no_network_module() -> None:
    assert _fresh_interpreter_added_modules() == []


def test_the_fresh_interpreter_check_can_fail() -> None:
    """Negative control: a network module imported after the baseline (ftplib is on the forbidden list and no dependency loads it) is reported."""
    assert "ftplib" in _fresh_interpreter_added_modules("import ftplib")
