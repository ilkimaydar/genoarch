"""No test and no module of the package reaches the network: the tests refuse connections, and no module imports a network library."""
import socket
from pathlib import Path

import genoarch_intake
import pytest

PACKAGE_DIR = Path(genoarch_intake.__file__).resolve().parent
MODULES = sorted(p for p in PACKAGE_DIR.glob("*.py"))
NETWORK_LIBRARIES = {"socket", "urllib", "urllib3", "http", "httpx", "requests", "aiohttp", "ssl", "ftplib", "smtplib", "telnetlib", "xmlrpc", "websockets"}


def test_the_conftest_refuses_outgoing_connections_and_name_lookups():
    with pytest.raises(OSError, match="refuse network access"):
        socket.create_connection(("192.0.2.1", 80), timeout=1)
    with pytest.raises(OSError, match="refuse network access"):
        socket.getaddrinfo("example.invalid", 80)
    with pytest.raises(OSError, match="refuse network access"):
        socket.socket().connect(("192.0.2.1", 80))


@pytest.mark.parametrize("path", MODULES, ids=lambda p: p.name)
def test_no_module_imports_a_network_library(path):
    import ast

    tree = ast.parse(path.read_text(encoding="utf-8"))
    imported = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    imported |= {(n.module or "").split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.level == 0}
    assert not imported & NETWORK_LIBRARIES


def test_the_network_switch_is_read_only_by_the_conftest_and_is_off_by_default():
    import os

    assert os.environ.get("GENOARCH_ALLOW_NETWORK") != "1"
    for path in MODULES:
        assert "GENOARCH_ALLOW_NETWORK" not in path.read_text(encoding="utf-8")
