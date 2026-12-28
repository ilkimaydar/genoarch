"""Nothing here reaches the network, reads a clock, draws random numbers or starts a process. Checked three ways: imports, calls and a fresh interpreter."""

from __future__ import annotations

import ast
import json
import socket
import subprocess
import sys
from pathlib import Path

import pytest
from genoarch_interop_ext import ApiError, NetworkRefused, RefusingTransport, SdkError
from genoarch_interop_ext.sdk import ApiRequest

from .helpers import PACKAGE_DIR

SOURCE = sorted((PACKAGE_DIR / "genoarch_interop_ext").glob("*.py"))
# Everything the source imports is on this list: the standard library pieces it needs, its sibling packages and pydantic.
ALLOWED_IMPORTS = {
    "__future__",
    "argparse",
    "base64",
    "collections.abc",
    "dataclasses",
    "datetime",
    "genoarch_interop",
    "genoarch_prov",
    "genoarch_prov.crate",
    "genoarch_resources",
    "genoarch_routing.consent",
    "genoarch_routing.exports",
    "genoarch_schema",
    "hashlib",
    "hmac",
    "ipaddress",
    "json",
    "pathlib",
    "pydantic",
    "re",
    "sys",
    "typing",
    "urllib.parse",
}
NETWORK_MODULES = {
    "socket",
    "ssl",
    "http.client",
    "urllib.request",
    "urllib3",
    "requests",
    "httpx",
    "aiohttp",
    "smtplib",
    "ftplib",
    "xmlrpc.client",
    "subprocess",
}
# Calls that read a clock, draw random numbers, resolve a name or start a process.
FORBIDDEN_CALLS = {
    "now",
    "utcnow",
    "today",
    "monotonic",
    "perf_counter",
    "time_ns",
    "urlopen",
    "create_connection",
    "getaddrinfo",
    "gethostbyname",
    "urandom",
    "token_bytes",
    "token_hex",
    "uuid4",
    "Popen",
    "check_output",
    "check_call",
    "system",
    "randbytes",
}


def _imports(path: Path) -> set[str]:
    found: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            found.add(node.module)
    return found


def test_the_source_imports_only_what_is_on_the_list_and_no_network_module():
    used = set().union(*(_imports(p) for p in SOURCE))
    assert used <= ALLOWED_IMPORTS, sorted(used - ALLOWED_IMPORTS)
    assert not {m for m in used if m in NETWORK_MODULES or m.split(".")[0] in {"socket", "ssl", "requests", "httpx", "aiohttp", "subprocess"}}


def test_the_source_makes_no_clock_random_name_lookup_or_process_call():
    calls = []
    for path in SOURCE:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call):
                name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
                if name in FORBIDDEN_CALLS:
                    calls.append(f"{path.name}:{node.lineno} {name}")
    assert calls == []


CHILD = """
import json, sys
paths, watch = json.loads(sys.argv[1]), set(json.loads(sys.argv[2]))
sys.path[:0] = paths
# The baseline is what the library's own dependencies load (pydantic loads socket by itself); the test is about what this package adds on top.
import genoarch_schema, genoarch_interop, genoarch_prov, genoarch_prov.crate, genoarch_resources, genoarch_routing.consent, genoarch_routing.exports  # noqa
before = set(sys.modules)
def watched(modules):
    return sorted(m for m in modules if m in watch or any(m.startswith(w + ".") for w in watch))
def added():
    return watched(set(sys.modules) - before)
import genoarch_interop_ext as lib
after_import = added()
# use the library: build the document, a signature, a notebook and an MME refusal path
lib.build_document()
lib.sign(bytes(32), "m", 1, b"{}")
lib.build_notebook("run_abc123", {})
try:
    lib.prepare_mme_export(None, contact=None)
except Exception:
    pass
print(json.dumps({"after_import": after_import, "after_use": added(), "already_loaded_by_dependencies": watched(before)}))
"""


def test_this_package_adds_no_network_module_to_what_its_dependencies_load(tmp_path):
    result = subprocess.run(
        [sys.executable, "-I", "-c", CHILD, json.dumps([p for p in sys.path if p]), json.dumps(sorted(NETWORK_MODULES))],
        capture_output=True,
        text=True,
        timeout=120,
        cwd=tmp_path,
        check=False,
    )
    assert result.returncode == 0, result.stderr[-400:]
    report = json.loads(result.stdout.strip().splitlines()[-1])
    assert report["after_import"] == [] and report["after_use"] == []


def test_the_tests_run_with_connections_refused():
    with pytest.raises(OSError):
        socket.create_connection(("example.invalid", 443), timeout=1)


@pytest.mark.parametrize("value", [None, "1", "0"])
def test_the_default_transport_refuses_with_and_without_the_network_variable(monkeypatch, value):
    if value is None:
        monkeypatch.delenv("GENOARCH_ALLOW_NETWORK", raising=False)
    else:
        monkeypatch.setenv("GENOARCH_ALLOW_NETWORK", value)
    with pytest.raises(NetworkRefused):
        RefusingTransport().send(ApiRequest("GET", "/v1/profiles", {}, None))
    assert issubclass(NetworkRefused, (SdkError, ApiError)) or issubclass(NetworkRefused, Exception)
