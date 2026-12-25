"""No network, no subprocess, no clock read, no environment read: proved three ways (the test run refuses connections, the library's imports are listed,
and a fresh interpreter that ran the library has loaded no network module that its own dependencies had not already loaded)."""

from __future__ import annotations

import ast
import json
import socket
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
from genoarch_routing import (
    Ledger,
    RoutingState,
    S08Input,
    build_deposit_package,
    route_case,
    run_cohort,
    run_export,
    run_triggers,
    run_yield,
    triage_matches,
)

from ._helpers import ON, S08, SB7, load, load_clean, make_ledger

PACKAGE_DIR = Path(__file__).resolve().parent.parent
LIBRARY = PACKAGE_DIR / "genoarch_routing"
SIBLINGS = ("genoarch_schema", "genoarch_interop", "genoarch_gov", "genoarch_prov")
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
ALLOWED_THIRD_PARTY = {"pydantic", "numpy", *SIBLINGS}


def imported_module_paths(path: Path) -> set:
    """Full dotted names of every absolute import in one file."""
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
    with pytest.raises(OSError, match="refuse network"):
        socket.socket().connect_ex(("host.invalid", 80))


def test_no_library_module_imports_a_network_or_process_module():
    for path in sorted(LIBRARY.glob("*.py")):
        assert not imported_modules(path) & FORBIDDEN_MODULES, (path.name, imported_modules(path) & FORBIDDEN_MODULES)


def test_the_library_depends_on_the_standard_library_numpy_pydantic_and_four_sibling_packages_only():
    stdlib = set(sys.stdlib_module_names) if hasattr(sys, "stdlib_module_names") else None
    for path in sorted(LIBRARY.glob("*.py")):
        for name in imported_modules(path):
            if name in ("genoarch_routing", "__future__") or name in ALLOWED_THIRD_PARTY:
                continue
            assert stdlib is None or name in stdlib, (path.name, name)


def test_no_library_module_reads_the_environment_or_a_clock():
    for path in sorted(LIBRARY.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        assert "os.environ" not in text and "getenv" not in text, path.name
        for needle in ("datetime.now", "date.today", ".today(", "time.time", "utcnow", "perf_counter", "time.sleep"):
            assert needle not in text, (path.name, needle)


def test_only_the_ledger_and_the_walkthrough_touch_a_file_and_only_where_the_caller_names_the_path():
    for path in sorted(LIBRARY.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        uses_files = any(needle in text for needle in ("open(", "write_text", "read_text", "write_bytes", "read_bytes"))
        assert uses_files == (path.name in ("yield_tracking.py", "walkthrough.py")), path.name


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


def test_every_entry_point_makes_no_connection_attempt(counted, tmp_path):
    raw = load_clean(S08, "example_r0.input.json")
    inp = S08Input.model_validate(raw)
    run_export(
        inp,
        on=ON,
        hpo_version="2026-09-01",
        created="2026-12-25T00:00:00Z",
        contact={"name": "N", "href": "H"},
        submitter={"submitterEmail": "E", "submitterFirstName": "F", "submitterLastName": "L", "submitterInstitution": "I"},
    )
    build_deposit_package(load_clean(SB7, "8d_input.synthetic.json"), on=ON)
    data = load_clean(SB7, "8e_input.synthetic.json")
    run_cohort(data)
    ledger = make_ledger(load(SB7, "8f_ledger.synthetic.json"))
    ledger.save(tmp_path / "l.jsonl")
    Ledger.load(tmp_path / "l.jsonl")
    run_yield(ledger)
    matches = load(SB7, "8g_input.synthetic.json")
    triage_matches(matches["export"], matches["matches"])
    run_triggers(load(SB7, "8h_input.synthetic.json"))
    route_case(RoutingState(cascade_status="ABSTAINED"))
    assert counted.calls == 0


def _fresh_interpreter_added_modules(extra_line: str = "") -> list:
    """Forbidden modules that the library added in a fresh interpreter, beyond what its own dependencies had already loaded.

    Python 3.12 loads socket, select, selectors and urllib as a side effect of importing pydantic, and Python 3.13 does not, so a plain "no forbidden
    module is loaded" check passes on one and fails on the other for reasons that are not this library's. The proof is a difference: import every
    dependency, take the module list, then import the library and run its entry points, and list what the library itself added.
    """
    dependencies = sorted({name for path in LIBRARY.glob("*.py") for name in imported_module_paths(path) if not name.startswith("genoarch_routing")})
    paths = [str(PACKAGE_DIR)] + [str(PACKAGE_DIR.parent / name) for name in SIBLINGS]
    code = textwrap.dedent(
        """
        import importlib, json, sys
        sys.path[:0] = %r
        for name in %r:
            importlib.import_module(name)
        before = set(sys.modules)
        import genoarch_routing as gr
        gr.route_case(gr.RoutingState(cascade_status="ABSTAINED", n_hpo_present=3))
        gr.make_abstention("no_baseline_run")
        gr.poisson_sf(3, 0.5)
        gr.percentile_rank(1.0, [0.0, 2.0])
        gr.event_id("release_pin", "k", "c")
        gr.generalise_terms(["HP:0001250"], {"HP:0001250": ["HP:0000118"]}, 1)
        %s
        added = sorted((set(sys.modules) - before) & %r)
        print(json.dumps(added))
        """
    ) % (paths, dependencies, extra_line or "pass", FORBIDDEN_MODULES)
    run = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stderr[-2000:]
    return json.loads(run.stdout.strip().splitlines()[-1])


def test_a_fresh_interpreter_that_ran_the_library_has_loaded_no_network_module():
    assert _fresh_interpreter_added_modules() == []


def test_the_fresh_interpreter_check_can_fail():
    """Negative control: a network module imported after the baseline (ftplib is on the forbidden list and no dependency loads it) is reported."""
    assert "ftplib" in _fresh_interpreter_added_modules("import ftplib")
