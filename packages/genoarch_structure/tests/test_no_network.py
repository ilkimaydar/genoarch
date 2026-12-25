"""No network, no subprocess, no clock reads: the test run refuses connections, the library's imports are listed, and a fresh interpreter that ran the cases
has loaded no network module beyond what its own dependencies loaded."""

import ast
import json
import socket
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

PACKAGE_DIR = Path(__file__).resolve().parent.parent
LIBRARY = PACKAGE_DIR / "genoarch_structure"
FORBIDDEN_MODULES = {
    "socket", "ssl", "http", "urllib", "urllib3", "requests", "httpx", "aiohttp", "ftplib", "smtplib", "telnetlib", "imaplib", "poplib", "xmlrpc",
    "subprocess", "asyncio", "multiprocessing", "webbrowser", "socketserver", "select", "selectors", "ctypes", "pty", "shlex",
}  # fmt: skip
ALLOWED_THIRD_PARTY = {"pydantic", "genoarch_schema", "genoarch_prov", "genoarch_resources"}
SOCKET_TRAP_FILE = "harness.py"  # the only file that names socket: it replaces socket.socket by a function that raises, to prove the cases open none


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


def test_no_library_module_imports_a_network_or_process_module_except_the_socket_trap():
    for path in sorted(LIBRARY.glob("*.py")):
        found = imported_modules(path) & FORBIDDEN_MODULES
        if path.name == SOCKET_TRAP_FILE:
            found -= {"socket"}
        assert not found, (path.name, found)


def module_level_imports(path: Path) -> set[str]:
    """Top-level module names that run when the module is imported: the statements of the module body, not those inside a function."""
    found: set[str] = set()
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Import):
            found.update(item.name.split(".")[0] for item in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            found.add(node.module.split(".")[0])
    return found


def test_no_library_module_loads_a_network_module_when_it_is_imported_not_even_the_socket_trap():
    """VER16-25: the self-check needs socket only while it runs, so harness.py imports it inside the function and importing the library loads nothing."""
    for path in sorted(LIBRARY.glob("*.py")):
        assert not module_level_imports(path) & FORBIDDEN_MODULES, path.name
    tree = ast.parse((LIBRARY / SOCKET_TRAP_FILE).read_text(encoding="utf-8"))
    trap = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_no_socket_opened")
    assert any(isinstance(m, ast.Import) and any(a.name == "socket" for a in m.names) for m in ast.walk(trap))


def test_the_socket_is_only_replaced_by_a_function_that_raises_never_called():
    tree = ast.parse((LIBRARY / SOCKET_TRAP_FILE).read_text(encoding="utf-8"))
    calls = [
        n
        for n in ast.walk(tree)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name) and n.func.value.id == "socket"
    ]
    assert calls == []


def test_the_library_depends_on_the_standard_library_pydantic_and_the_sibling_packages_only():
    stdlib = set(sys.stdlib_module_names) if hasattr(sys, "stdlib_module_names") else None
    for path in sorted(LIBRARY.glob("*.py")):
        for name in imported_modules(path):
            if name in ("genoarch_structure", "__future__") or name in ALLOWED_THIRD_PARTY:
                continue
            assert stdlib is None or name in stdlib, (path.name, name)


def test_no_library_module_reads_the_environment_or_the_wall_clock():
    for path in sorted(LIBRARY.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        assert "os.environ" not in text and "getenv" not in text, path.name
        assert "datetime.now" not in text and "time.time" not in text and "utcnow" not in text and "date.today" not in text, path.name


class Counter:
    def __init__(self):
        self.calls = 0

    def __call__(self, *args, **kwargs):
        self.calls += 1
        raise OSError("counted")


def test_running_every_example_and_the_self_check_makes_no_connection_attempt(monkeypatch):
    from genoarch_structure.harness import case_files, load_case, run_case, selfcheck

    counter = Counter()
    for owner, name in ((socket.socket, "connect"), (socket.socket, "connect_ex"), (socket, "create_connection"), (socket, "getaddrinfo")):
        monkeypatch.setattr(owner, name, counter)
    for path in case_files():
        run_case(load_case(path))
    selfcheck()
    assert counter.calls == 0


def _fresh_interpreter_added_modules(extra_line: str = "") -> list[str]:
    """Forbidden modules that the library added in a fresh interpreter, beyond what its own dependencies and named modules had already loaded.

    Python 3.12 loads socket, select, selectors and urllib as a side effect of importing pydantic; Python 3.13 does not. The proof is a difference:
    import every module the library names, take the module list, then import the library, run every example, and list what the library added.
    """
    dependencies = sorted({name for path in LIBRARY.glob("*.py") for name in imported_module_paths(path) if not name.startswith("genoarch_structure")})
    paths = [str(PACKAGE_DIR)] + [str(PACKAGE_DIR.parent / sibling) for sibling in ("genoarch_schema", "genoarch_prov", "genoarch_resources")]
    code = textwrap.dedent(
        """
        import importlib, json, sys
        sys.path[:0] = %r
        for name in %r:
            importlib.import_module(name)
        before = set(sys.modules)
        import genoarch_structure as gs
        for path in gs.harness.case_files():
            gs.run_case(gs.load_case(path))
        %s
        added = sorted((set(sys.modules) - before) & %r)
        print(json.dumps(added))
        """
    ) % (paths, dependencies, extra_line or "pass", FORBIDDEN_MODULES)
    run = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stderr[-2000:]
    return json.loads(run.stdout.strip().splitlines()[-1])


def test_a_fresh_interpreter_that_ran_every_example_has_loaded_no_network_module_of_its_own():
    assert _fresh_interpreter_added_modules() == []


def test_the_fresh_interpreter_check_can_fail():
    """Negative control: a network module imported after the baseline (ftplib is on the forbidden list and no dependency loads it) is reported."""
    assert "ftplib" in _fresh_interpreter_added_modules("import ftplib")
