"""No network, no subprocess, no clock reads that the caller did not ask for: proved three ways (the test run refuses connections, the library's
imports are listed, and a fresh interpreter that ran the gate has loaded no network module)."""

from __future__ import annotations

import ast
import socket
import subprocess
import sys
import textwrap
from pathlib import Path

import genoarch_gov as gov
import pytest
from genoarch_gov import acceptance

from ._helpers import ALL_ACTIONS, BASE_CONTEXT, NAMES, NOW, load_example

PACKAGE_DIR = Path(__file__).resolve().parent.parent
LIBRARY = PACKAGE_DIR / "genoarch_gov"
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
ALLOWED_THIRD_PARTY = {"pydantic", "genoarch_schema", "jsonschema"}  # jsonschema only inside acceptance.run, and only when installed


def imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(item.name.split(".")[0] for item in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            found.add(node.module.split(".")[0])
    return found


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


def test_the_library_depends_on_pydantic_and_the_schema_package_only():
    stdlib = set(sys.stdlib_module_names) if hasattr(sys, "stdlib_module_names") else None
    for path in sorted(LIBRARY.glob("*.py")):
        for name in imported_modules(path):
            if name in ("genoarch_gov", "__future__") or name in ALLOWED_THIRD_PARTY:
                continue
            assert stdlib is None or name in stdlib, (path.name, name)


def test_no_library_module_reads_the_environment_or_the_wall_clock_except_through_the_clock_module():
    for path in sorted(LIBRARY.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        assert "os.environ" not in text and "getenv" not in text, path.name
        if path.name != "clock.py":
            assert "datetime.now" not in text and "time.time" not in text and "utcnow" not in text, path.name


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


def test_the_gate_makes_no_connection_attempt_for_any_example_and_action(counted):
    for name in NAMES:
        rec = load_example(name)
        for action in ALL_ACTIONS:
            gov.check(rec, action, BASE_CONTEXT[action], gov.INSTITUTION_PROFILE, now=NOW)
            gov.check(rec, action, {}, None, now=NOW)
    assert counted.calls == 0


def test_the_other_entry_points_make_no_connection_attempt_either(counted, tmp_path):
    rec = load_example("cgr_c1_deidentified")
    gov.project(rec)
    gov.check_amendment(rec, rec, now=NOW)
    log = gov.GovernanceLog.from_records([rec])
    gov.verify_chain([rec])
    gov.write_log(tmp_path / "log.jsonl", log)
    gov.read_log(tmp_path / "log.jsonl")
    acceptance.run()
    assert counted.calls == 0


def test_a_fresh_interpreter_that_ran_the_gate_has_loaded_no_network_module():
    code = textwrap.dedent(
        """
        import json, sys
        sys.path[:0] = [%r, %r]
        import genoarch_gov as gov
        rec = json.load(open(%r))
        for action, ctx in (("egress", {"level": "E1"}), ("persistence", {"where": "server"}), ("model_call", {"kind": "local_only"}),
                            ("purpose", {"purpose": "research"}), ("licence_use", {"licence_class": "B"}), ("export", {"sharing_level": 1})):
            gov.check(rec, action, ctx)
        gov.project(rec)
        gov.verify_chain([rec])
        bad = sorted(set(sys.modules) & %r)
        print(json.dumps(bad))
        """
    ) % (
        str(PACKAGE_DIR),
        str(PACKAGE_DIR.parent / "genoarch_schema"),
        str(PACKAGE_DIR / "examples" / "sf1_cgr" / "cgr_c1_deidentified.synthetic.json"),
        FORBIDDEN_MODULES,
    )
    run = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stderr[-2000:]
    assert run.stdout.strip() == "[]", run.stdout


def test_the_clock_is_the_only_place_that_can_read_the_wall_clock_and_a_passed_value_is_used_as_given(monkeypatch):
    from genoarch_gov import clock

    calls = []
    monkeypatch.setattr(clock, "system_clock", lambda: calls.append(1) or NOW)
    rec = load_example("cgr_c1_deidentified")
    gov.check(rec, "egress", {"level": "E0"}, now=NOW)
    assert calls == []
