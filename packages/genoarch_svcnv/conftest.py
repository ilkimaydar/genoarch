"""Test setup for the package.

* Puts this package directory (first) and the sibling packages it imports (`genoarch_schema`, `genoarch_interop`, `genoarch_prov`) on sys.path, so
  `import genoarch_svcnv` and the sibling imports work without installing anything.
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
for sibling in ("genoarch_schema", "genoarch_interop", "genoarch_prov"):
    sibling_dir = PACKAGE_DIR.parent / sibling
    if sibling_dir.is_dir() and str(sibling_dir) not in sys.path:
        sys.path.append(str(sibling_dir))

HYPOTHESIS_TESTS = ["tests/test_properties.py"]
collect_ignore = [] if importlib.util.find_spec("hypothesis") else HYPOTHESIS_TESTS


class NetworkRefused(OSError):
    """The guard's own exception. Tests that prove the guard works assert this class, not a bare OSError (VER11-014: a timeout would also be an OSError)."""


def network_allowed() -> bool:
    """True only when the environment explicitly opts in."""
    return os.environ.get("GENOARCH_ALLOW_NETWORK") == "1"


@pytest.fixture(autouse=True)
def _refuse_network(monkeypatch):
    """Make every outgoing connection and name lookup raise, so no test can reach the network by accident."""
    if network_allowed():
        return

    def refuse(*args, **kwargs):
        raise NetworkRefused("the genoarch_svcnv tests refuse network access (GENOARCH_ALLOW_NETWORK=1 lifts this)")

    for owner, name in ((socket.socket, "connect"), (socket.socket, "connect_ex"), (socket, "create_connection"), (socket, "getaddrinfo")):
        monkeypatch.setattr(owner, name, refuse)


@pytest.fixture
def network_refused_type():
    return NetworkRefused
