"""The library makes no network or process call, reads no file outside the example loader and the command line, and needs nothing from the environment."""

import ast
import json
import os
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


@pytest.mark.skipif(
    os.environ.get("GENOARCH_ALLOW_NETWORK") == "1",
    reason="GENOARCH_ALLOW_NETWORK=1 switches the socket guard off, so the refusal this test asserts is not in force in this run (VER32C-004)",
)
def test_the_test_run_itself_refuses_sockets(network_refused_type):
    # The skip reads the variable itself, not the network_allowed helper of conftest.py: a helper that wrongly said "allowed" must not hide a missing guard.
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


@pytest.mark.parametrize(
    "allow,outcome",
    [(None, "1 passed"), ("1", "1 skipped"), ("0", "1 passed")],
    ids=["default run", "opt-in set", "value 0 keeps the guard on"],
)
def test_the_socket_test_passes_in_the_default_run_and_skips_with_the_opt_in(allow, outcome):
    """VER32C-004: a fresh session of the socket test passes without the variable and skips, naming it, with GENOARCH_ALLOW_NETWORK=1.

    VER33B-003: the value 0 keeps the guard on (the conftest lifts it only for the exact text 1), so the test must pass there and print no variable name; a skip
    condition of "the variable is set" would skip. The child's environment is scrubbed of the variable before the case sets it: a scrub that is lost shows only
    in the run of the suite that has the opt-in set, not in the default run."""
    env = {k: v for k, v in os.environ.items() if k not in ("GENOARCH_ALLOW_NETWORK", "PYTEST_ADDOPTS")}
    if allow:
        env["GENOARCH_ALLOW_NETWORK"] = allow
    target = f"{Path(__file__)}::test_the_test_run_itself_refuses_sockets"
    done = subprocess.run(
        [sys.executable, "-B", "-m", "pytest", "-q", "-rs", "-p", "no:cacheprovider", target],
        capture_output=True, text=True, check=False, timeout=120, env=env, cwd=PACKAGE.parent,
    )
    assert done.returncode == 0, done.stdout
    assert outcome in done.stdout.strip().splitlines()[-1], done.stdout
    assert ("GENOARCH_ALLOW_NETWORK" in done.stdout) == (allow == "1"), done.stdout
