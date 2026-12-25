"""No network, no subprocess, no environment variable and no clock read in the library: proved three ways. The test run refuses connections, the library's
imports are listed, and a fresh interpreter that ran both features loaded no network module that the library itself added."""

from __future__ import annotations

import ast
import json
import socket
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
from genoarch_entry import ConsentCase, ReplayStepClient, run_question

from ._helpers import NOW, NOW_GATES, actor, allowlist, event, scenario, valid_question

PACKAGE_DIR = Path(__file__).resolve().parent.parent
LIBRARY = PACKAGE_DIR / "genoarch_entry"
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
    "genoarch_connectors",
}
ALLOWED_THIRD_PARTY = {"pydantic", "genoarch_schema", "genoarch_gov", "genoarch_prov"}
LIBRARY_FILES = sorted(LIBRARY.glob("*.py"))


def imported_module_paths(path: Path) -> set:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(item.name for item in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            found.add(node.module)
    return found


def imported_modules(path: Path) -> set:
    return {name.split(".")[0] for name in imported_module_paths(path)}


def test_the_test_run_itself_refuses_outgoing_connections():
    with pytest.raises(OSError, match="refuse network"):
        socket.create_connection(("host.invalid", 80))
    with pytest.raises(OSError, match="refuse network"):
        socket.getaddrinfo("host.invalid", 80)
    with pytest.raises(OSError, match="refuse network"):
        socket.socket().connect(("host.invalid", 80))


def test_no_library_module_imports_a_network_or_process_module_and_the_connectors_package_is_not_imported():
    for path in LIBRARY_FILES:
        assert not imported_modules(path) & FORBIDDEN_MODULES, (path.name, imported_modules(path) & FORBIDDEN_MODULES)


def test_the_library_depends_on_pydantic_and_the_sibling_packages_named_in_the_readme_only():
    stdlib = set(sys.stdlib_module_names) if hasattr(sys, "stdlib_module_names") else None
    for path in LIBRARY_FILES:
        for name in imported_modules(path):
            if name in ("genoarch_entry", "__future__") or name in ALLOWED_THIRD_PARTY:
                continue
            assert stdlib is None or name in stdlib, (path.name, name)


def test_no_library_module_reads_the_environment_the_wall_clock_or_a_random_source():
    for path in LIBRARY_FILES:
        text = path.read_text(encoding="utf-8")
        for needle in ("os.environ", "getenv", "datetime.now", "time.time", "utcnow", "import random", "uuid"):
            assert needle not in text, (path.name, needle)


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


def test_a_question_run_and_a_consent_event_make_no_connection_attempt(counted):
    run = run_question(valid_question(), allowlist(), NOW_GATES, "owner", ReplayStepClient(), attestation_made=True)
    assert run.dossier is not None
    sc = scenario()
    case = ConsentCase(sc["chain"], sc["artefacts"])
    assert case.apply(event("withdrawn"), actor("human_admin"), now=NOW).ok
    case.run_expiry_timer("2028-01-02T09:00:00Z")
    assert counted.calls == 0


def test_a_fresh_interpreter_that_ran_both_features_loaded_no_network_module_that_the_library_added():
    """Python 3.12 loads socket, select, selectors and urllib as a side effect of importing pydantic and pathlib; 3.13 does not. The proof is a
    difference: import every dependency first, take the module list, import the library, run it, and list what it added."""
    dependencies = sorted({name for path in LIBRARY_FILES for name in imported_module_paths(path) if not name.startswith("genoarch_entry")})
    siblings = [str(PACKAGE_DIR.parent / n) for n in ("genoarch_schema", "genoarch_gov", "genoarch_prov")]
    code = textwrap.dedent(
        """
        import importlib, json, sys
        sys.path[:0] = %r
        for name in %r:
            importlib.import_module(name)
        before = set(sys.modules)
        import genoarch_entry as ge
        sc = json.load(open(%r))
        case = ge.ConsentCase(sc["chain"], sc["artefacts"])
        result = case.apply(sc["events"]["withdrawn"], sc["actors"]["human_admin"], now="2026-12-23T12:00:00Z")
        assert result.ok
        data = json.load(open(%r))
        allow = ge.AllowList.from_mapping(data["allowlist"])
        run = ge.run_question(data["question"], allow, data["gate_records"], "owner", ge.ReplayStepClient(), attestation_made=True)
        assert run.dossier is not None
        added = sorted((set(sys.modules) - before) & set(%r))
        print(json.dumps(added))
        """
    ) % (
        [str(PACKAGE_DIR)] + siblings,
        dependencies,
        str(PACKAGE_DIR / "examples" / "consent_run.input.synthetic.json"),
        str(PACKAGE_DIR / "examples" / "question_run.input.synthetic.json"),
        sorted(FORBIDDEN_MODULES | {"urllib.request", "http.client"}),
    )
    done = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=60)  # noqa: S603
    assert done.returncode == 0, done.stderr[-800:]
    assert json.loads(done.stdout.strip().splitlines()[-1]) == []
