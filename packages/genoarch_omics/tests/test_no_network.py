"""No network, no subprocess, no wall clock, no random source: the test run refuses sockets, the imports are listed, and a fresh interpreter that ran the
worked example added no network module beyond what its own dependencies had already loaded."""

import ast
import json
import socket
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
from helpers import EXAMPLES, PACKAGE_DIR

LIBRARY = PACKAGE_DIR / "genoarch_omics"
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
    "random",
    "secrets",
    "uuid",
}
SIBLINGS = ("genoarch_prov", "genoarch_resources", "genoarch_interop", "genoarch_schema")
ALLOWED_THIRD_PARTY = {"pydantic", "numpy", *SIBLINGS}


def imported_modules(path: Path):
    found = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found.update(item.name for item in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            found.add(node.module)
    return found


def test_the_test_run_refuses_outgoing_connections():
    for call in (
        lambda: socket.create_connection(("host.invalid", 80)),
        lambda: socket.getaddrinfo("host.invalid", 80),
        lambda: socket.socket().connect(("host.invalid", 80)),
    ):
        with pytest.raises(OSError, match="refuse network"):
            call()


def test_no_module_imports_a_network_process_or_random_module():
    for path in sorted(LIBRARY.glob("*.py")):
        roots = {name.split(".")[0] for name in imported_modules(path)}
        assert not roots & FORBIDDEN, (path.name, roots & FORBIDDEN)


def test_dependencies_are_the_standard_library_numpy_pydantic_and_the_sibling_packages():
    stdlib = set(sys.stdlib_module_names) if hasattr(sys, "stdlib_module_names") else None
    for path in sorted(LIBRARY.glob("*.py")):
        for name in {name.split(".")[0] for name in imported_modules(path)}:
            if name in ("genoarch_omics", "__future__") or name in ALLOWED_THIRD_PARTY:
                continue
            assert stdlib is None or name in stdlib, (path.name, name)


def test_nothing_reads_the_environment_the_clock_or_a_random_source():
    for path in sorted(LIBRARY.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        for needle in (
            "os.environ",
            "getenv",
            "datetime.now",
            "date.today",
            "time.time",
            "utcnow",
            "perf_counter",
            "default_rng",
            "np.random",
            "import random",
        ):
            assert needle not in text, (path.name, needle)


def test_pyproject_lists_only_pydantic_and_numpy_as_dependencies():
    text = (PACKAGE_DIR / "pyproject.toml").read_text(encoding="utf-8")
    dependencies = text.split("\ndependencies = [", 1)[1].split("]", 1)[0]
    names = sorted(item.strip().strip('"').split(">")[0] for item in dependencies.split(",") if item.strip())
    assert names == ["numpy", "pydantic"] and 'version = "0.1.0"' in text and 'name = "genoarch-omics"' in text


def fresh_interpreter_added(extra: str = "pass"):
    """Forbidden modules that the package added in a fresh interpreter, beyond what its own dependencies had already loaded (Python 3.12 loads socket as a
    side effect of importing pydantic; 3.13 does not, so the proof is a difference)."""
    dependencies = sorted({name for path in LIBRARY.glob("*.py") for name in imported_modules(path) if not name.startswith("genoarch_omics")})
    code = textwrap.dedent(
        """
        import importlib, json, sys
        sys.path[:0] = %r
        for name in %r:
            importlib.import_module(name)
        before = set(sys.modules)
        from genoarch_omics.__main__ import worked_example
        worked_example(__import__("pathlib").Path(%r))
        %s
        print(json.dumps(sorted((set(sys.modules) - before) & %r)))
        """
    ) % ([str(PACKAGE_DIR), *(str(PACKAGE_DIR.parent / name) for name in SIBLINGS)], dependencies, str(EXAMPLES), extra, FORBIDDEN)
    run = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stderr[-2000:]
    return json.loads(run.stdout.strip().splitlines()[-1])


def test_a_fresh_interpreter_that_ran_the_worked_example_loaded_no_network_module():
    assert fresh_interpreter_added() == []


def test_the_fresh_interpreter_check_can_fail():
    assert "ftplib" in fresh_interpreter_added("import ftplib")
