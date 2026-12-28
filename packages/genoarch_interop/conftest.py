"""Test setup for the package.

* Puts this package directory and the sibling `genoarch_schema` package on sys.path, so both import without being installed.
* The hypothesis property tests are skipped at collection time when hypothesis is not installed.
* Every test runs with outgoing connections refused, unless the environment sets GENOARCH_ALLOW_NETWORK=1 (no test here needs it).
* `GENOARCH_PHENOPACKET_STORE_DIR` (read by the conformance tests, not here) points at a read-only copy of the Phenopacket Store;
  `GENOARCH_STORE_STRIDE` (also read there) sets how many files are skipped between samples.
"""
import importlib.util
import os
import socket
import sys
from pathlib import Path

import pytest

PACKAGE_DIR = Path(__file__).resolve().parent
SCHEMA_DIR = PACKAGE_DIR.parent / "genoarch_schema"
for entry in (str(SCHEMA_DIR), str(PACKAGE_DIR)):
    if entry not in sys.path:
        sys.path.insert(0, entry)

HYPOTHESIS_TESTS = ["tests/test_properties_key.py", "tests/test_properties_cascade.py", "tests/test_properties_roundtrip.py"]
collect_ignore = [] if importlib.util.find_spec("hypothesis") else HYPOTHESIS_TESTS


if importlib.util.find_spec("hypothesis"):
    from hypothesis import settings

    # No example database on disk (it would put a `.hypothesis` directory in the package), and no wall-clock deadline on a shared machine.
    settings.register_profile("genoarch", database=None, deadline=None)
    settings.load_profile("genoarch")


def network_allowed() -> bool:
    """True only when the environment explicitly opts in."""
    return os.environ.get("GENOARCH_ALLOW_NETWORK") == "1"


@pytest.fixture(autouse=True)
def _refuse_network(monkeypatch):
    """Make every outgoing connection and name lookup raise, so no test can reach the network by accident."""
    if network_allowed():
        return

    def refuse(*args, **kwargs):
        raise OSError("the genoarch_interop tests refuse network access (GENOARCH_ALLOW_NETWORK=1 lifts this)")

    for owner, name in ((socket.socket, "connect"), (socket.socket, "connect_ex"), (socket, "create_connection"), (socket, "getaddrinfo")):
        monkeypatch.setattr(owner, name, refuse)
