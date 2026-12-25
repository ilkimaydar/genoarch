"""The library makes no network or process call, reads no file outside the example loader and the command line, and needs nothing from the environment."""

import ast
import json
import socket
import subprocess
import sys
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parent.parent / "genoarch_svcnv"
NETWORK = {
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
    "xmlrpc",
    "websockets",
    "subprocess",
    "webbrowser",
}
FILE_READERS = {"example.py", "cli.py"}


def modules():
    return sorted(PACKAGE.glob("*.py"))


def imported_roots(path: Path) -> set:
    roots = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            roots.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            roots.add(node.module.split(".")[0])
    return roots


@pytest.mark.parametrize("path", modules(), ids=lambda p: p.name)
def test_no_module_imports_a_network_or_process_library(path):
    assert not imported_roots(path) & NETWORK


@pytest.mark.parametrize("path", modules(), ids=lambda p: p.name)
def test_only_the_example_loader_and_the_cli_touch_files(path):
    if path.name in FILE_READERS:
        return
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    assert not names & {"open", "read_text", "read_bytes", "write_text", "write_bytes", "listdir", "environ", "getenv", "system", "popen"}


def test_no_module_reads_a_clock_or_a_random_source_without_a_seed():
    for path in modules():
        text = path.read_text(encoding="utf-8")
        assert "time.time(" not in text and "datetime.now(" not in text and "utcnow(" not in text and "uuid" not in text
        if "random" in text:
            assert path.name == "harness.py" and "random.Random(" in text


def test_importing_the_package_adds_no_network_module_in_a_fresh_interpreter():
    code = (
        "import json, sys\n"
        "sys.path[:0] = json.loads(sys.argv[1])\n"
        "import genoarch_schema, genoarch_interop, genoarch_prov\n"
        "before = set(sys.modules)\n"
        "import genoarch_svcnv, genoarch_svcnv.cli, genoarch_svcnv.harness, genoarch_svcnv.provenance, genoarch_svcnv.envelope\n"
        "print(json.dumps(sorted(set(sys.modules) - before)))\n"
    )
    done = subprocess.run([sys.executable, "-c", code, json.dumps([p for p in sys.path if p])], capture_output=True, text=True, check=False, timeout=60)
    assert done.returncode == 0, done.stderr
    added = {m.split(".")[0] for m in json.loads(done.stdout)}
    assert "genoarch_svcnv" in added and not added & NETWORK


def test_the_test_run_itself_refuses_sockets(network_refused_type):
    # VER11-014: the guard's own class, not Exception or OSError, which a timeout or an unreachable host would also raise.
    with pytest.raises(network_refused_type):
        socket.create_connection(("127.0.0.1", 9), timeout=0.1)
    with pytest.raises(network_refused_type):
        socket.getaddrinfo("example.invalid", 80)
    sock = socket.socket()
    try:
        with pytest.raises(network_refused_type):
            sock.connect(("127.0.0.1", 9))
    finally:
        sock.close()
