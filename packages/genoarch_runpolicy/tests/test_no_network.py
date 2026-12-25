"""The package reaches no network, reads no clock and no environment variable, and starts no program."""
import ast
import json
import socket
import subprocess
import sys
from pathlib import Path
from typing import List, Set

import pytest

PACKAGE_DIR = Path(__file__).resolve().parent.parent
LIBRARY = PACKAGE_DIR / "genoarch_runpolicy"
SIBLINGS = ("genoarch_schema", "genoarch_dag", "genoarch_prov", "genoarch_resources", "genoarch_interop")

NETWORK_MODULES = {
    "socket", "ssl", "urllib.request", "http.client", "http.server", "requests", "urllib3", "httpx", "aiohttp", "websockets", "ftplib", "smtplib",
    "poplib", "imaplib", "telnetlib", "xmlrpc", "asyncio", "subprocess", "webbrowser", "ctypes",
}


def library_files() -> List[Path]:
    return sorted(LIBRARY.glob("*.py"))


def imported_modules(path: Path) -> Set[str]:
    found: Set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
            found.update(f"{node.module}.{alias.name}" for alias in node.names)
    return found


def test_the_conftest_guard_stops_every_way_of_opening_a_connection():
    with pytest.raises(OSError):
        socket.create_connection(("example.invalid", 80))
    with pytest.raises(OSError):
        socket.getaddrinfo("example.invalid", 80)
    with socket.socket() as sock:
        with pytest.raises(OSError):
            sock.connect(("127.0.0.1", 9))
        with pytest.raises(OSError):
            sock.connect_ex(("127.0.0.1", 9))


@pytest.mark.parametrize("path", library_files(), ids=lambda p: p.name)
def test_no_library_module_imports_anything_that_can_reach_a_network_or_start_a_program(path):
    hits = sorted(name for name in imported_modules(path) if any(name == bad or name.startswith(bad + ".") for bad in NETWORK_MODULES))
    assert hits == []


@pytest.mark.parametrize("path", library_files(), ids=lambda p: p.name)
def test_no_library_module_reads_the_clock_or_the_environment(path):
    source = path.read_text(encoding="utf-8")
    needles = (".now(", ".utcnow(", ".today(", "time.time(", "time.monotonic(", "perf_counter", "os.environ", "os.getenv", "getpass", "import time")
    for needle in needles:
        assert needle not in source, (path.name, needle)


def test_only_the_export_module_and_the_worked_example_touch_files():
    touchers = []
    for path in library_files():
        text = path.read_text(encoding="utf-8")
        if any(token in text for token in ("open(", "read_text(", "read_bytes(", "write_text(", "write_bytes(", "mkstemp", "fdopen")):
            touchers.append(path.name)
    assert touchers == ["export.py", "worked_example.py"]


def test_importing_the_library_loads_no_network_module_that_its_dependencies_had_not_loaded():
    code = (
        "import sys\n"
        f"sys.path[:0] = {[str(PACKAGE_DIR.parent / name) for name in SIBLINGS] + [str(PACKAGE_DIR)]!r}\n"
        "import pydantic, genoarch_schema, genoarch_resources, genoarch_interop\n"
        "before = set(sys.modules)\n"
        "import genoarch_runpolicy, genoarch_runpolicy.gate\n"
        "new = sorted(set(sys.modules) - before)\n"
        f"bad = {sorted(NETWORK_MODULES)!r}\n"
        "hits = [m for m in new if any(m == b or m.startswith(b + '.') for b in bad)]\n"
        "print(__import__('json').dumps({'new': len(new), 'hits': hits}))\n"
    )
    done = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, check=True, timeout=60)  # noqa: S603 - the test's own interpreter, fixed code
    report = json.loads(done.stdout.strip().splitlines()[-1])
    assert report["hits"] == [] and report["new"] > 0
