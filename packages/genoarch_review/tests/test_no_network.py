"""The layer sends nothing and contacts no third party: no network, mail or process module is imported, no clock or environment is read by the
library, no connection is attempted by the whole walkthrough, and a fresh interpreter that imported the library has loaded no forbidden module beyond
what its dependencies loaded (the before and after comparison pattern of the gate package; a bare "no network module is loaded" check fails on 3.12)."""

from __future__ import annotations

import ast
import json
import socket
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
from genoarch_review import example

from ._helpers import EXAMPLES, PACKAGE_DIR, gov_record

LIBRARY = PACKAGE_DIR / "genoarch_review"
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
    "email",
    "mailbox",
    "smtpd",
    "nntplib",
}
ALLOWED_THIRD_PARTY = {"pydantic", "genoarch_schema", "genoarch_prov", "genoarch_gov", "genoarch_interop", "genoarch_privacy"}
SIBLINGS = ("genoarch_schema", "genoarch_prov", "genoarch_gov", "genoarch_interop", "genoarch_privacy")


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


def test_no_library_module_imports_a_network_mail_or_process_module():
    for path in sorted(LIBRARY.glob("*.py")):
        assert not imported_modules(path) & FORBIDDEN_MODULES, (path.name, imported_modules(path) & FORBIDDEN_MODULES)


def test_the_library_depends_on_the_standard_library_pydantic_and_the_genoarch_packages_only():
    stdlib = set(sys.stdlib_module_names) if hasattr(sys, "stdlib_module_names") else None
    for path in sorted(LIBRARY.glob("*.py")):
        for name in imported_modules(path):
            if name in ("genoarch_review", "__future__") or name in ALLOWED_THIRD_PARTY:
                continue
            assert stdlib is None or name in stdlib, (path.name, name)


def test_no_library_module_reads_the_clock_the_environment_randomness_or_a_process():
    for path in sorted(LIBRARY.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        for needle in (
            "os.environ",
            "getenv",
            "datetime.now",
            "utcnow",
            "time.time",
            "time.monotonic",
            "perf_counter",
            "import random",
            "secrets",
            "uuid",
            "os.system",
            "Popen",
            "urlopen",
        ):
            assert needle not in text, (path.name, needle)


class Counter:
    def __init__(self):
        self.calls = 0

    def __call__(self, *args, **kwargs):
        self.calls += 1
        raise OSError("counted")


def test_the_whole_walkthrough_makes_no_connection_attempt(monkeypatch):
    counter = Counter()
    for owner, name in ((socket.socket, "connect"), (socket.socket, "connect_ex"), (socket, "create_connection"), (socket, "getaddrinfo")):
        monkeypatch.setattr(owner, name, counter)
    lines = example.run(example.build_input(), gov_record())
    assert len(lines) > 30 and counter.calls == 0


def _fresh_interpreter_added_modules(extra_line: str = "") -> list[str]:
    """Forbidden modules that the library added in a fresh interpreter, beyond what its own dependencies had already loaded."""
    dependencies = sorted({name for path in LIBRARY.glob("*.py") for name in imported_module_paths(path) if not name.startswith("genoarch_review")})
    code = textwrap.dedent(
        """
        import importlib, json, sys
        sys.path[:0] = %r
        for name in %r:
            importlib.import_module(name)
        before = set(sys.modules)
        import genoarch_review
        from genoarch_review import example
        record = json.load(open(%r))
        example.run(example.build_input(), record)
        %s
        added = sorted((set(sys.modules) - before) & %r)
        print(json.dumps(added))
        """
    ) % (
        [str(PACKAGE_DIR)] + [str(PACKAGE_DIR.parent / name) for name in SIBLINGS],
        dependencies,
        str(EXAMPLES / "cgr_c0_public_case.synthetic.json"),
        extra_line or "pass",
        FORBIDDEN_MODULES,
    )
    run = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stderr[-2000:]
    return json.loads(run.stdout.strip().splitlines()[-1])


def test_a_fresh_interpreter_that_ran_the_walkthrough_has_loaded_no_forbidden_module():
    assert _fresh_interpreter_added_modules() == []


def test_the_fresh_interpreter_check_can_fail():
    """Negative control: a forbidden module imported after the baseline (ftplib is not loaded by any dependency) is reported."""
    assert "ftplib" in _fresh_interpreter_added_modules("import ftplib")


def test_no_module_builds_a_mail_a_webhook_a_message_or_a_matchmaking_call():
    for path in sorted(LIBRARY.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        names = {node.name for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
        assert not {
            n for n in names if any(word in n.lower() for word in ("sendmail", "send_mail", "webhook", "smtp", "matchmaker", "mme_request", "post_to", "http_"))
        }, path.name
