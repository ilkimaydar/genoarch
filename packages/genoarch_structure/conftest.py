"""Test setup for the package.

* Puts this package directory and the sibling packages it imports (`genoarch_schema`, `genoarch_prov`, `genoarch_resources`) on sys.path, so they
  import without being installed.
* The hypothesis property tests are skipped at collection time when hypothesis is not installed.
* Every test runs with outgoing connections refused, unless the environment sets GENOARCH_ALLOW_NETWORK=1 (no test here needs it).
"""

import importlib.util
import os
import socket
import sys
from pathlib import Path

import pytest

PACKAGE_DIR = Path(__file__).resolve().parent
for sibling in ("genoarch_resources", "genoarch_prov", "genoarch_schema"):
    entry = str(PACKAGE_DIR.parent / sibling)
    if entry not in sys.path:
        sys.path.insert(0, entry)
if str(PACKAGE_DIR) not in sys.path:
    sys.path.insert(0, str(PACKAGE_DIR))

HYPOTHESIS_TESTS = ["tests/test_properties.py"]
collect_ignore = [] if importlib.util.find_spec("hypothesis") else HYPOTHESIS_TESTS

if importlib.util.find_spec("hypothesis"):
    from hypothesis import settings

    # No example database on disk and no wall-clock deadline on a shared machine; derandomised so a failure reproduces.
    settings.register_profile("structure", database=None, deadline=None, derandomize=True, max_examples=60)
    settings.load_profile("structure")


def network_allowed() -> bool:
    """True only when the environment explicitly opts in."""
    return os.environ.get("GENOARCH_ALLOW_NETWORK") == "1"


@pytest.fixture(autouse=True)
def _refuse_network(monkeypatch):
    """Make every outgoing connection and name lookup raise, so no test can reach the network by accident."""
    if network_allowed():
        return

    def refuse(*args, **kwargs):
        raise OSError("the genoarch_structure tests refuse network access (GENOARCH_ALLOW_NETWORK=1 lifts this)")

    for owner, name in ((socket.socket, "connect"), (socket.socket, "connect_ex"), (socket, "create_connection"), (socket, "getaddrinfo")):
        monkeypatch.setattr(owner, name, refuse)
