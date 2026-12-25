"""The library opens no connection and loads no network client: checked in a fresh interpreter by comparing ``sys.modules`` before and after the import."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1]
# network clients. ``socket`` is not listed: pydantic (through genoarch_schema) loads it for an unrelated reason, and the check is on what this library adds.
NETWORK_MODULES = ["ssl", "http.client", "urllib.request", "urllib3", "requests", "httpx", "aiohttp", "ftplib", "smtplib", "xmlrpc.client"]
SCRIPT = r"""
import json, sys
before = set(sys.modules)
import genoarch_replay
from genoarch_replay import admit, drive, seal_record, verify_record, usage_report  # the public calls that do the work
after_import = set(sys.modules)
import socket
def refuse(*a, **k):
    raise OSError("connections are refused in this test")
for owner, name in ((socket.socket, "connect"), (socket.socket, "connect_ex"), (socket, "create_connection"), (socket, "getaddrinfo")):
    setattr(owner, name, refuse)
import io, contextlib
from genoarch_replay.worked_example import DEFAULT_INPUT, main
names = %(names)r
buffer = io.StringIO()
with contextlib.redirect_stdout(buffer):
    code = main([str(DEFAULT_INPUT)])  # the same entry point as python -m genoarch_replay.worked_example <input>
print(json.dumps({
    "new_network_on_import": sorted(m for m in names if m in after_import and m not in before),
    "exit_code": code,
    "stdout": buffer.getvalue(),
}))
"""


def test_importing_the_library_loads_no_network_client_and_the_worked_example_runs_with_connections_refused(tmp_path):
    """One fresh interpreter: import, then run the worked example entry point with every connection refused, and compare its output with the golden file."""
    paths = [str(p) for p in sys.path if p and ("genoarch_" in p or p == str(PACKAGE))]
    env = {"PATH": os.environ.get("PATH", ""), "PYTHONPATH": os.pathsep.join(paths), "PYTHONHASHSEED": "0"}
    done = subprocess.run([sys.executable, "-B", "-c", SCRIPT % {"names": NETWORK_MODULES}], cwd=tmp_path, env=env, capture_output=True, text=True, timeout=90)
    assert done.returncode == 0, done.stderr
    result = json.loads(done.stdout.strip().splitlines()[-1])
    assert result["new_network_on_import"] == [] and result["exit_code"] == 0
    golden = (PACKAGE / "tests" / "golden" / "worked_example.golden.json").read_text(encoding="utf-8")
    assert result["stdout"] == golden  # the command-line bytes are the golden bytes
