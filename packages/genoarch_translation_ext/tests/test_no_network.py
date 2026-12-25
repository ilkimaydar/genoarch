"""No network, no subprocess, no clock read, no environment read: proved three ways, in the pattern of genoarch_gov's test. The test run refuses
connections (conftest), the library's imports are listed, and a fresh interpreter that ran the whole example added no network module of its own."""

import ast
import json
import socket
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

PACKAGE_DIR = Path(__file__).resolve().parent.parent
LIBRARY = PACKAGE_DIR / "genoarch_translation_ext"
FORBIDDEN_MODULES = {
    "socket", "ssl", "http", "urllib", "urllib3", "requests", "httpx", "aiohttp", "ftplib", "smtplib", "telnetlib", "imaplib", "poplib", "xmlrpc",
    "subprocess", "asyncio", "multiprocessing", "webbrowser", "socketserver", "select", "selectors", "ctypes", "pty", "shlex",
}  # fmt: skip
ALLOWED_THIRD_PARTY = {"pydantic", "genoarch_schema", "genoarch_prov", "genoarch_interop"}
OPTIONAL_LAZY = {"pyarrow"}  # imported inside one function only, and only for the Parquet target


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
    with pytest.raises(OSError, match="refuse network"):
        socket.socket().connect_ex(("host.invalid", 80))


def test_no_library_module_imports_a_network_or_process_module():
    for path in sorted(LIBRARY.glob("*.py")):
        assert not imported_modules(path) & FORBIDDEN_MODULES, (path.name, imported_modules(path) & FORBIDDEN_MODULES)


def test_the_library_depends_on_the_standard_library_pydantic_and_three_genoarch_packages_only():
    stdlib = set(sys.stdlib_module_names) if hasattr(sys, "stdlib_module_names") else None
    for path in sorted(LIBRARY.glob("*.py")):
        for name in imported_modules(path):
            if name in ("genoarch_translation_ext", "__future__") or name in ALLOWED_THIRD_PARTY or name in OPTIONAL_LAZY:
                continue
            assert stdlib is None or name in stdlib, (path.name, name)


def test_the_only_optional_import_is_pyarrow_and_it_is_inside_a_function():
    inside, top_level = [], []
    for path in sorted(LIBRARY.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""]
                top_level += [(path.name, n) for n in names if n.split(".")[0] in OPTIONAL_LAZY]
        for fn in ast.walk(tree):
            if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for node in ast.walk(fn):
                    if isinstance(node, (ast.Import, ast.ImportFrom)):
                        names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""]
                        inside += [(path.name, n) for n in names if n.split(".")[0] in OPTIONAL_LAZY]
    assert top_level == [] and inside and {name for name, _ in inside} == {"export.py"}


def test_no_library_module_reads_the_environment_or_the_wall_clock_or_the_network_by_name():
    for path in sorted(LIBRARY.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        for needle in ("os.environ", "getenv", "datetime.now", "date.today", "time.time", "utcnow", "time.sleep", "urlopen", "requests.", "httpx."):
            assert needle not in text, (path.name, needle)


def test_the_fetch_cache_takes_its_fetcher_and_sleeper_as_arguments_and_has_no_default_that_reaches_out():
    import inspect

    from genoarch_translation_ext import TrialFetchCache

    parameters = inspect.signature(TrialFetchCache).parameters
    for name in ("fetch_one", "sleep"):
        assert name in parameters and parameters[name].default is inspect.Parameter.empty, name


class Counter:
    def __init__(self):
        self.calls = 0

    def __call__(self, *args, **kwargs):
        self.calls += 1
        raise OSError("counted")


@pytest.fixture
def counted(monkeypatch):
    counter = Counter()
    for owner, name in ((socket.socket, "connect"), (socket.socket, "connect_ex"), (socket, "create_connection"), (socket, "getaddrinfo")):
        monkeypatch.setattr(owner, name, counter)
    return counter


def test_the_whole_example_makes_no_connection_attempt(counted, tmp_path):
    from genoarch_translation_ext import worked_example

    text = worked_example.run(out=tmp_path)
    assert "SYNTHETIC" in text and counted.calls == 0 and any(tmp_path.iterdir())


def _fresh_interpreter_added_modules(extra_line: str = "") -> list[str]:
    """Forbidden modules that the library added in a fresh interpreter, beyond what its own dependencies had already loaded.

    Python 3.12 loads socket, select, selectors and urllib as a side effect of importing pydantic; Python 3.13 does not, so a plain "no forbidden module
    is loaded" check would pass on one and fail on the other for reasons that are not this library's. The proof is a difference: import every module the
    library names, take the module list, then import the library, run the whole example, and list what the library itself added. A direct import
    anywhere in the library is still caught by the import-list test above.
    """
    dependencies = sorted({name for path in LIBRARY.glob("*.py") for name in imported_module_paths(path) if not name.startswith("genoarch_translation_ext")})
    dependencies = [name for name in dependencies if name.split(".")[0] not in OPTIONAL_LAZY]
    code = textwrap.dedent(
        """
        import importlib, json, sys
        sys.path[:0] = [%r, %r, %r, %r]
        for name in %r:
            importlib.import_module(name)
        before = set(sys.modules)
        import genoarch_translation_ext as T
        from genoarch_translation_ext import worked_example
        worked_example.run()
        %s
        added = sorted((set(sys.modules) - before) & %r)
        print(json.dumps(added))
        """
    ) % (
        str(PACKAGE_DIR),
        str(PACKAGE_DIR.parent / "genoarch_interop"),
        str(PACKAGE_DIR.parent / "genoarch_prov"),
        str(PACKAGE_DIR.parent / "genoarch_schema"),
        dependencies,
        extra_line or "pass",
        FORBIDDEN_MODULES,
    )
    run = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stderr[-2000:]
    return json.loads(run.stdout.strip().splitlines()[-1])


def test_a_fresh_interpreter_that_ran_the_whole_example_loaded_no_network_module_of_its_own():
    assert _fresh_interpreter_added_modules() == []


def test_the_fresh_interpreter_check_can_fail():
    """Negative control: a network module imported after the baseline (ftplib is on the forbidden list and no dependency loads it) is reported."""
    assert "ftplib" in _fresh_interpreter_added_modules("import ftplib")
