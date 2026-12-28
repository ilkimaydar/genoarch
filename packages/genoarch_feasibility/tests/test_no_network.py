"""No network, no subprocess, no clock or environment read in the library: proved three ways (the test run refuses connections, the library's imports are
listed, and a fresh interpreter that ran the example added no network module beyond what its dependencies had already loaded)."""

from __future__ import annotations

import ast
import json
import socket
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
from genoarch_feasibility.__main__ import run_bundle

PACKAGE_DIR = Path(__file__).resolve().parent.parent
LIBRARY = PACKAGE_DIR / "genoarch_feasibility"
BUNDLE = PACKAGE_DIR / "examples" / "s18_example.synthetic.json"
FORBIDDEN_MODULES = {
    "socket", "ssl", "http", "urllib", "urllib3", "requests", "httpx", "aiohttp", "ftplib", "smtplib", "telnetlib", "imaplib", "poplib", "xmlrpc",
    "subprocess", "asyncio", "multiprocessing", "webbrowser", "socketserver", "select", "selectors", "ctypes", "pty", "shlex",
}  # fmt: skip
ALLOWED_THIRD_PARTY = {"pydantic", "genoarch_schema", "genoarch_prov"}
NOT_IMPORTED = (
    "genoarch_dag",
    "genoarch_resources",
    "genoarch_connectors",
    "genoarch_interop",
    "genoarch_phenotyping",
    "genoarch_gov",
    "genoarch_privacy",
    "genoarch_qa",
)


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
    with pytest.raises(OSError, match="refuse network"):
        socket.socket().connect(("host.invalid", 80))


def test_no_library_module_imports_a_network_or_process_module():
    for path in sorted(LIBRARY.glob("*.py")):
        assert not imported_modules(path) & FORBIDDEN_MODULES, (path.name, imported_modules(path) & FORBIDDEN_MODULES)


def test_the_library_depends_on_pydantic_the_schema_package_and_the_provenance_package_only():
    stdlib = set(sys.stdlib_module_names) if hasattr(sys, "stdlib_module_names") else None
    for path in sorted(LIBRARY.glob("*.py")):
        for name in imported_modules(path):
            if name in ("genoarch_feasibility", "__future__") or name in ALLOWED_THIRD_PARTY:
                continue
            assert stdlib is None or name in stdlib, (path.name, name)


def test_no_package_that_does_not_exist_yet_is_imported():
    for path in sorted(LIBRARY.glob("*.py")):
        assert not imported_modules(path) & set(NOT_IMPORTED), path.name
        assert "genoarch_target" not in imported_modules(path), "S09 is a local shim until the target package is merged"


def test_the_pyproject_lists_names_version_and_dependencies_only():
    text = (PACKAGE_DIR / "pyproject.toml").read_text(encoding="utf-8")
    assert (
        'name = "genoarch-feasibility"' in text and 'version = "0.1.0"' in text and "genoarch-schema" in text and "genoarch-prov" in text and "pydantic" in text
    )


def test_no_library_module_reads_the_environment_the_wall_clock_or_a_random_source():
    for path in sorted(LIBRARY.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        assert "os.environ" not in text and "getenv" not in text, path.name
        for needle in ("datetime.now", "time.time", "utcnow", "import random", "uuid", "secrets"):
            assert needle not in text, (path.name, needle)


class Counter:
    def __init__(self):
        self.calls = 0

    def __call__(self, *args, **kwargs):
        self.calls += 1
        raise OSError("counted")


def test_running_the_example_makes_no_connection_attempt(monkeypatch):
    counter = Counter()
    for owner, name in ((socket.socket, "connect"), (socket.socket, "connect_ex"), (socket, "create_connection"), (socket, "getaddrinfo")):
        monkeypatch.setattr(owner, name, counter)
    run_bundle(json.loads(BUNDLE.read_text(encoding="utf-8")))
    assert counter.calls == 0


def _fresh_interpreter_added_modules(extra_line: str = "") -> list[str]:
    """Forbidden modules that the library added in a fresh interpreter, beyond what its own dependencies had already loaded.

    Some interpreter versions load socket, select and urllib as a side effect of importing pydantic, so a plain "none is loaded" check would test the
    dependency, not this library. The proof is a difference: import every module the library names, take the module list, import the library and run the
    example, then list what the library added. A direct import anywhere in the library is also caught by the import-list test above.
    """
    dependencies = sorted({name for path in LIBRARY.glob("*.py") for name in imported_module_paths(path) if not name.startswith("genoarch_feasibility")})
    code = textwrap.dedent(
        """
        import importlib, json, sys
        sys.dont_write_bytecode = True
        sys.path[:0] = [%r, %r, %r]
        for name in %r:
            importlib.import_module(name)
        before = set(sys.modules)
        from genoarch_feasibility.__main__ import run_bundle
        run_bundle(json.load(open(%r)))
        %s
        added = sorted((set(sys.modules) - before) & %r)
        print(json.dumps(added))
        """
    ) % (
        str(PACKAGE_DIR),
        str(PACKAGE_DIR.parent / "genoarch_schema"),
        str(PACKAGE_DIR.parent / "genoarch_prov"),
        dependencies,
        str(BUNDLE),
        extra_line or "pass",
        FORBIDDEN_MODULES,
    )
    run = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stderr[-2000:]
    return json.loads(run.stdout.strip().splitlines()[-1])


def test_a_fresh_interpreter_that_ran_the_example_has_loaded_no_network_module_beyond_its_dependencies():
    assert _fresh_interpreter_added_modules() == []


def test_the_fresh_interpreter_check_can_fail():
    """Negative control: a network module imported after the baseline (ftplib is on the forbidden list and no dependency loads it) is reported."""
    assert "ftplib" in _fresh_interpreter_added_modules("import ftplib")
