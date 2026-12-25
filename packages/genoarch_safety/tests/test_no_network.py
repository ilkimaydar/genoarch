"""No network, no subprocess, no clock or environment read that the caller did not hand in: proved three ways (the test run refuses connections, the
library's imports are listed, and a fresh interpreter that ran the screen has loaded no network module that the library itself added)."""

from __future__ import annotations

import ast
import functools
import json
import socket
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
from genoarch_safety import ReplayReader, render_step15, render_text, screen, to_stage_result
from genoarch_safety.__main__ import main
from genoarch_safety.fixtures import build_worked_example_fixtures, write_fixtures

from .helpers import CLOCK, EXAMPLES, PACKAGE_DIR, example_input

LIBRARY = PACKAGE_DIR / "genoarch_safety"
SIBLINGS = ("genoarch_schema", "genoarch_connectors", "genoarch_resources", "genoarch_prov")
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
ALLOWED_THIRD_PARTY = {"pydantic"} | set(SIBLINGS)


def imported_module_paths(path: Path) -> set[str]:
    """Full dotted names of every absolute import in one file."""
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


def test_the_library_depends_on_the_standard_library_pydantic_and_the_named_siblings_only():
    stdlib = set(sys.stdlib_module_names) if hasattr(sys, "stdlib_module_names") else None
    for path in sorted(LIBRARY.glob("*.py")):
        for name in imported_modules(path):
            if name in ("genoarch_safety", "__future__") or name in ALLOWED_THIRD_PARTY:
                continue
            assert stdlib is None or name in stdlib, (path.name, name)


def test_the_library_does_not_import_a_live_transport_or_a_network_client_class():
    for path in sorted(LIBRARY.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        for fragment in ("LiveTransport", "UrllibTransport", "HttpxTransport", "urlopen", "requests.get", "httpx.Client"):
            assert fragment not in text, (path.name, fragment)


def test_no_library_module_reads_the_environment_or_the_wall_clock():
    for path in sorted(LIBRARY.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        assert "os.environ" not in text and "getenv" not in text, path.name
        assert "datetime.now" not in text and "time.time" not in text and "utcnow" not in text and ".today()" not in text, path.name
        assert "import os" not in text and "from os" not in text, path.name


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


def test_the_screen_and_every_rendering_make_no_connection_attempt(counted, tmp_path):
    from genoarch_connectors import ReplayTransport

    inp = example_input()
    fixtures = build_worked_example_fixtures(inp)
    result = screen(inp, ReplayReader(ReplayTransport(fixtures), CLOCK))
    for out in result.outputs:
        render_step15(out)
        render_text(out)
    to_stage_result(inp, result)
    write_fixtures(inp, tmp_path)
    assert counted.calls == 0


def test_the_command_line_makes_no_connection_attempt_either(counted, tmp_path, capsys):
    write_fixtures(example_input(), tmp_path)
    for fmt in ("text", "step15", "output"):
        assert main([str(EXAMPLES / "s14_input.synthetic.json"), "--fixtures", str(tmp_path), "--format", fmt]) == 0
    assert counted.calls == 0 and capsys.readouterr().out


@functools.lru_cache(maxsize=1)
def _fresh_interpreter_runs() -> tuple[list[str], list[str]]:
    """Forbidden modules that the library added in a fresh interpreter, beyond what its own dependencies had already loaded: (clean run, run after a
    network module was imported on purpose). One interpreter does both, so the suite pays for one start-up.

    Python 3.12 loads socket, select, selectors and urllib as a side effect of importing pydantic and pathlib; Python 3.13 does not. A plain "no forbidden
    module is loaded" check passes on 3.13 and fails on 3.12 for reasons that are not this library's. The proof is a difference: import every module the
    library names (dependencies and standard modules), take the module list, then import the library, run the screen, and list what the library itself
    added. A direct import anywhere in the library is still caught by the import-list test above.
    """
    dependencies = sorted({name for path in LIBRARY.glob("*.py") for name in imported_module_paths(path) if not name.startswith("genoarch_safety")})
    code = textwrap.dedent(
        """
        import importlib, json, sys
        sys.path[:0] = %r
        for name in %r:
            importlib.import_module(name)
        before = set(sys.modules)
        import genoarch_safety as s14
        from genoarch_connectors import ReplayTransport
        from genoarch_safety.fixtures import build_worked_example_fixtures, load_example_input
        from datetime import datetime, timezone
        from pathlib import Path
        inp = load_example_input(Path(%r))
        reader = s14.ReplayReader(ReplayTransport(build_worked_example_fixtures(inp)), lambda: datetime(2026, 12, 23, 10, 0, 0, tzinfo=timezone.utc))
        result = s14.screen(inp, reader)
        for out in result.outputs:
            s14.render_step15(out)
            s14.render_text(out)
        s14.to_stage_result(inp, result)
        forbidden = %r
        print(json.dumps(sorted((set(sys.modules) - before) & forbidden)))
        import ftplib
        print(json.dumps(sorted((set(sys.modules) - before) & forbidden)))
        """
    ) % (
        [str(PACKAGE_DIR)] + [str(PACKAGE_DIR.parent / name) for name in SIBLINGS],
        dependencies,
        str(EXAMPLES / "s14_input.synthetic.json"),
        FORBIDDEN_MODULES,
    )
    run = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stderr[-2000:]
    first, second = run.stdout.strip().splitlines()[-2:]
    return json.loads(first), json.loads(second)


def test_a_fresh_interpreter_that_ran_the_screen_has_loaded_no_network_module_that_the_library_added():
    assert _fresh_interpreter_runs()[0] == []


def test_the_fresh_interpreter_check_can_fail():
    """Negative control: a network module imported after the baseline (ftplib is on the forbidden list and is not loaded by any dependency) is reported."""
    assert "ftplib" in _fresh_interpreter_runs()[1]


def test_no_environment_variable_changes_the_output(monkeypatch):
    from .helpers import worked_result

    base = json.dumps([o.to_dict() for o in worked_result().outputs], sort_keys=True)
    for name, value in (
        ("HTTP_PROXY", "http://px.invalid:3128"),
        ("HTTPS_PROXY", "http://px.invalid:3128"),
        ("TZ", "Asia/Tokyo"),
        ("LANG", "tr_TR.UTF-8"),
        ("PYTHONHASHSEED", "7"),
    ):
        monkeypatch.setenv(name, value)
    from genoarch_connectors import ReplayTransport

    inp = example_input()
    again = screen(inp, ReplayReader(ReplayTransport(build_worked_example_fixtures(inp)), CLOCK))
    assert json.dumps([o.to_dict() for o in again.outputs], sort_keys=True) == base
