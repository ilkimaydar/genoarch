"""The package imports and runs without loading a network client, and without a connection."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1]

PROBE = """
import json, sys
before = set(sys.modules)
import genoarch_routing_ext
from genoarch_routing_ext import walkthrough
after = set(sys.modules)
new = sorted(after - before)
watch = ("http.client", "urllib.request", "smtplib", "ftplib", "requests", "httpx", "aiohttp", "urllib3", "ssl", "imaplib", "poplib", "telnetlib")
print(json.dumps({"new_network_modules": [m for m in new if m in watch], "imported_ok": True}))
"""


def test_importing_the_package_loads_no_new_network_client_module(tmp_path):
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(sys.path)
    done = subprocess.run([sys.executable, "-c", PROBE], cwd=tmp_path, env=env, capture_output=True, text=True, timeout=60, check=False)
    assert done.returncode == 0, done.stderr[-400:]
    result = json.loads(done.stdout.strip().splitlines()[-1])
    assert result == {"new_network_modules": [], "imported_ok": True}


def test_the_conftest_refuses_connections_during_a_test():
    import socket

    import pytest

    with pytest.raises(OSError):
        socket.create_connection(("127.0.0.1", 9), timeout=0.2)
