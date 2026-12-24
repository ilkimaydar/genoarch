"""Proof that nothing in this package reaches a network unless ``GENOARCH_ALLOW_NETWORK=1``, and then only through ``HttpFetcher``.

The conftest guard makes every socket call fail the test; these tests check the guard itself, scan the source for network-capable imports,
and run the offline demonstration with sockets blocked.
"""

import ast
import hashlib
import os
import runpy
import socket
import subprocess
import sys
from pathlib import Path
from typing import List, Set

import httpx
import pytest
from genoarch_resources import CacheClient, HttpFetcher, NetworkRefusedError, OfflineMissError

PACKAGE_DIR = Path(__file__).resolve().parent.parent
LIBRARY = PACKAGE_DIR / "genoarch_resources"
GOLDEN = Path(__file__).resolve().parent / "golden"

# modules that can open a connection or start another program
NETWORK_MODULES = {
    "socket",
    "ssl",
    "urllib.request",
    "http.client",
    "http.server",
    "requests",
    "urllib3",
    "aiohttp",
    "websockets",
    "ftplib",
    "smtplib",
    "poplib",
    "imaplib",
    "telnetlib",
    "xmlrpc",
    "asyncio",
    "subprocess",
    "webbrowser",
    "ctypes",
}


def library_files() -> List[Path]:
    return sorted(LIBRARY.glob("*.py"))


def imported_modules(path: Path) -> Set[str]:
    """Every module name imported anywhere in a file, including imports inside functions."""
    found: Set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
            found.update(f"{node.module}.{alias.name}" for alias in node.names)
    return found


def clear_proxy_and_certificate_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy", "SSL_CERT_FILE", "SSL_CERT_DIR", "REQUESTS_CA_BUNDLE"):
        monkeypatch.delenv(name, raising=False)


# the guard itself


def test_the_guard_stops_every_way_of_opening_a_connection() -> None:
    with pytest.raises(AssertionError, match="network connection"):
        socket.create_connection(("example.org", 80))
    with pytest.raises(AssertionError, match="network connection"):
        socket.getaddrinfo("example.org", 80)
    with socket.socket() as sock:
        with pytest.raises(AssertionError, match="network connection"):
            sock.connect(("127.0.0.1", 9))
        with pytest.raises(AssertionError, match="network connection"):
            sock.connect_ex(("127.0.0.1", 9))


def test_every_test_starts_with_the_network_switch_off() -> None:
    assert "GENOARCH_ALLOW_NETWORK" not in os.environ


# what the code can do


@pytest.mark.parametrize("path", library_files(), ids=lambda p: p.name)
def test_no_library_module_imports_anything_that_can_reach_a_network_or_start_a_program(path: Path) -> None:
    imported = imported_modules(path)
    hits = sorted(name for name in imported if any(name == bad or name.startswith(bad + ".") for bad in NETWORK_MODULES))
    assert hits == []


def test_only_the_fetch_module_imports_httpx() -> None:
    importers = [p.name for p in library_files() if any(name == "httpx" or name.startswith("httpx.") for name in imported_modules(p))]
    assert importers == ["fetch.py"]


def test_httpx_is_imported_inside_the_call_not_at_module_level() -> None:
    tree = ast.parse((LIBRARY / "fetch.py").read_text(encoding="utf-8"))
    top_level = [n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]
    names = {alias.name for n in top_level if isinstance(n, ast.Import) for alias in n.names} | {n.module for n in top_level if isinstance(n, ast.ImportFrom)}
    assert "httpx" not in names


def test_the_process_environment_is_read_in_the_fetch_module_only() -> None:
    readers = []
    for path in library_files():
        source = path.read_text(encoding="utf-8")
        if "os.environ" in source or "os.getenv" in source or "environ" in imported_modules(path):
            readers.append(path.name)
    assert readers == ["fetch.py"]


@pytest.mark.parametrize("code", ["import genoarch_resources", "import genoarch_resources.cli", "from genoarch_resources import CacheClient, Register"])
def test_importing_the_package_does_not_import_httpx_or_socket_machinery(code: str) -> None:
    probe = code + "; import sys; print('httpx' in sys.modules, 'requests' in sys.modules, 'urllib3' in sys.modules)"
    done = subprocess.run([sys.executable, "-c", probe], cwd=PACKAGE_DIR, capture_output=True, text=True, timeout=120, env={"PATH": "/usr/bin:/bin"})
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == "False False False"


# the refusal, and what is left when the switch is on


URL = "https://example.org/files/payload.bin"
DIGEST = hashlib.sha256(b"SYNTHETIC payload").hexdigest()


def test_without_the_switch_a_download_is_refused_before_any_socket_is_touched(tmp_path: Path) -> None:
    with pytest.raises(NetworkRefusedError):
        CacheClient(tmp_path).fetch(URL, DIGEST)


def test_with_the_switch_on_the_only_thing_left_standing_is_the_test_guard(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    clear_proxy_and_certificate_variables(monkeypatch)
    monkeypatch.setenv("GENOARCH_ALLOW_NETWORK", "1")
    with pytest.raises(AssertionError, match="network connection"):
        CacheClient(tmp_path).fetch(URL, DIGEST)
    assert list((tmp_path / "objects").glob("*/*")) == []


def test_an_offline_client_never_reaches_the_switch_check(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GENOARCH_ALLOW_NETWORK", "1")
    calls: List[str] = []

    def must_not_be_called(url: str, offset: int = 0) -> None:
        calls.append(url)

    with pytest.raises(OfflineMissError):
        CacheClient(tmp_path, must_not_be_called, offline=True).fetch(URL, DIGEST)  # type: ignore[arg-type]
    assert calls == []


def test_a_fetcher_built_with_a_test_transport_never_needs_the_switch() -> None:
    fetcher = HttpFetcher(transport=httpx.MockTransport(lambda request: httpx.Response(200, stream=httpx.ByteStream(b"x"))))
    assert b"".join(fetcher(URL).chunks) == b"x"


# the demonstration


def test_the_offline_demo_runs_with_sockets_blocked_and_prints_the_expected_text(capsys: pytest.CaptureFixture, package_dir: Path) -> None:
    runpy.run_path(str(package_dir / "examples" / "offline_demo.py"), run_name="__main__")
    assert capsys.readouterr().out == (GOLDEN / "offline_demo_output.txt").read_text(encoding="utf-8")
