"""The library opens no connection and loads no network client: checked in a fresh interpreter by comparing ``sys.modules`` before and after the import."""

from __future__ import annotations

import json
import os
import subprocess
import sys

from ._helpers import GOLDEN_DIR, PACKAGE

# network clients. ``socket`` is not listed: pydantic loads it for an unrelated reason, and the check is on what this library adds.
NETWORK_MODULES = ["ssl", "http.client", "urllib.request", "urllib3", "requests", "httpx", "aiohttp", "ftplib", "smtplib", "xmlrpc.client"]
SCRIPT = r"""
import json, sys
before = set(sys.modules)
import genoarch_release_gate
from genoarch_release_gate.worked_example import DEFAULT_INPUT, main
after_import = set(sys.modules)
import socket
def refuse(*a, **k):
    raise OSError("connections are refused in this test")
for owner, name in ((socket.socket, "connect"), (socket.socket, "connect_ex"), (socket, "create_connection"), (socket, "getaddrinfo")):
    setattr(owner, name, refuse)
import io, contextlib
buffer = io.StringIO()
with contextlib.redirect_stdout(buffer):
    code = main([str(DEFAULT_INPUT)])
names = %(names)r
print(json.dumps({"new_network_on_import": sorted(m for m in names if m in sys.modules and m not in before), "exit_code": code, "stdout": buffer.getvalue()}))
"""


def test_import_loads_no_network_client_and_the_example_runs_with_connections_refused(tmp_path):
    paths = [str(p) for p in sys.path if p and ("genoarch_" in p or p == str(PACKAGE))]
    env = {"PATH": os.environ.get("PATH", ""), "PYTHONPATH": os.pathsep.join(paths), "PYTHONHASHSEED": "0"}
    done = subprocess.run([sys.executable, "-B", "-c", SCRIPT % {"names": NETWORK_MODULES}], cwd=tmp_path, env=env, capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stderr
    result = json.loads(done.stdout.strip().splitlines()[-1])
    assert result["new_network_on_import"] == [] and result["exit_code"] == 0
    assert result["stdout"] == (GOLDEN_DIR / "worked_example.golden.txt").read_text(encoding="utf-8")


def test_the_example_output_does_not_depend_on_the_hash_seed(tmp_path):
    outputs = set()
    paths = [str(p) for p in sys.path if p and ("genoarch_" in p or p == str(PACKAGE))]
    for seed in ("0", "1", "12345"):
        env = {"PATH": os.environ.get("PATH", ""), "PYTHONPATH": os.pathsep.join(paths), "PYTHONHASHSEED": seed}
        done = subprocess.run(
            [sys.executable, "-B", "-m", "genoarch_release_gate.worked_example"], cwd=tmp_path, env=env, capture_output=True, text=True, timeout=120
        )
        assert done.returncode == 0, done.stderr
        outputs.add(done.stdout)
    assert len(outputs) == 1
