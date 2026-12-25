"""Test setup for the package.

* Puts this package directory (first) and the sibling packages it imports on sys.path, so `import genoarch_svcnv_ext` and the sibling imports work without
  installing anything.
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
if str(PACKAGE_DIR) not in sys.path:
    sys.path.insert(0, str(PACKAGE_DIR))
SIBLINGS = (
    "genoarch_schema",
    "genoarch_prov",
    "genoarch_dag",
    "genoarch_interop",
    "genoarch_connectors",
    "genoarch_svcnv",
    "genoarch_casebook",
)
for sibling in SIBLINGS:
    sibling_dir = PACKAGE_DIR.parent / sibling
    if sibling_dir.is_dir() and str(sibling_dir) not in sys.path:
        sys.path.append(str(sibling_dir))

HYPOTHESIS_TESTS = ["tests/test_properties.py"]
collect_ignore = [] if importlib.util.find_spec("hypothesis") else HYPOTHESIS_TESTS


def network_allowed() -> bool:
    """True only when the environment explicitly opts in."""
    return os.environ.get("GENOARCH_ALLOW_NETWORK") == "1"


class NetworkRefused(OSError):
    """Raised by the test guard in place of a connection attempt (a fixture-defined class, so a test can tell the guard from any other OSError)."""


@pytest.fixture(autouse=True)
def _refuse_network(monkeypatch):
    """Make every outgoing connection and name lookup raise `NetworkRefused`, so no test can reach the network by accident."""
    if network_allowed():
        return

    def refuse(*args, **kwargs):
        raise NetworkRefused("the genoarch_svcnv_ext tests refuse network access (GENOARCH_ALLOW_NETWORK=1 lifts this)")

    for owner, name in ((socket.socket, "connect"), (socket.socket, "connect_ex"), (socket, "create_connection"), (socket, "getaddrinfo")):
        monkeypatch.setattr(owner, name, refuse)
