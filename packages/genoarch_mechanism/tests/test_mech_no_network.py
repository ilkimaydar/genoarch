"""No network in a fresh interpreter: importing the library adds no network module on top of its dependencies, and a full replay run works with every
socket entry point disabled. The sys.modules comparison is before and after the import; a network module that a dependency already loaded is not counted."""

from __future__ import annotations

import ast
import json
import subprocess
import sys

from mech_helpers import EXAMPLES, PACKAGE

NETWORK_MODULES = {
    "socket",
    "ssl",
    "http.client",
    "urllib.request",
    "requests",
    "httpx",
    "urllib3",
    "aiohttp",
    "ftplib",
    "smtplib",
    "xmlrpc.client",
    "websockets",
}
SIBLINGS = ("genoarch_schema", "genoarch_prov", "genoarch_resources", "genoarch_connectors", "genoarch_interop")

SCRIPT = r"""
import json, sys
paths = json.loads(sys.argv[1])
for p in reversed(paths):
    sys.path.insert(0, p)
import genoarch_schema, genoarch_prov, genoarch_resources, genoarch_connectors, genoarch_interop
before = set(sys.modules)
import genoarch_mechanism
new = sorted(set(sys.modules) - before)
import socket
def refuse(*a, **k):
    raise OSError("network disabled for this check")
socket.socket.connect = refuse
socket.socket.connect_ex = refuse
socket.create_connection = refuse
socket.getaddrinfo = refuse
from genoarch_mechanism.__main__ import main
status = main(["run", "--case", sys.argv[2], "--examples-dir", sys.argv[3], "--out", sys.argv[4]])
print(json.dumps({"new": new, "status": status}))
"""


def test_import_adds_no_network_module_and_a_replay_run_works_offline(tmp_path):
    paths = [str(PACKAGE)] + [str(PACKAGE.parent / name) for name in SIBLINGS]
    out_file = tmp_path / "out.json"
    result = subprocess.run(
        [sys.executable, "-I", "-c", SCRIPT, json.dumps(paths), str(EXAMPLES / "case_scenario1.synthetic.json"), str(EXAMPLES), str(out_file)],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr[-2000:]
    report = json.loads(result.stdout.strip().splitlines()[-1])
    assert report["status"] == 0
    added = sorted(m for m in report["new"] if m in NETWORK_MODULES)
    assert added == [], f"the library itself loaded network modules: {added}"
    assert any(m.startswith("genoarch_mechanism") for m in report["new"])  # the comparison is not vacuous
    assert out_file.read_text(encoding="utf-8") == (EXAMPLES / "golden_scenario1.synthetic.json").read_text(encoding="utf-8")
    assert "output_digest d06a729c" in result.stderr


def test_no_module_of_the_library_imports_a_network_client():
    for path in sorted((PACKAGE / "genoarch_mechanism").glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                names = [node.module]
            for name in names:
                assert name not in NETWORK_MODULES and name.split(".")[0] not in {"requests", "httpx", "urllib3", "aiohttp", "socket", "ssl"}, (
                    f"{path.name} imports {name}"
                )


def test_the_only_transport_in_the_cli_is_the_replay_one():
    text = (PACKAGE / "genoarch_mechanism" / "__main__.py").read_text(encoding="utf-8")
    assert "ReplayTransport" in text and "LiveTransport" not in text
