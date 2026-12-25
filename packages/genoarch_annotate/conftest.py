"""Test setup for genoarch_annotate.

* Puts this package directory and the sibling packages it imports (genoarch_schema, genoarch_prov, genoarch_interop) on sys.path, so
  everything imports without being installed.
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
PACKAGES_DIR = PACKAGE_DIR.parent
for _name in ("genoarch_interop", "genoarch_prov", "genoarch_schema"):
    _entry = str(PACKAGES_DIR / _name)
    if _entry not in sys.path:
        sys.path.insert(0, _entry)
if str(PACKAGE_DIR) not in sys.path:
    sys.path.insert(0, str(PACKAGE_DIR))

HYPOTHESIS_TESTS = ["tests/test_properties.py"]
collect_ignore = [] if importlib.util.find_spec("hypothesis") else HYPOTHESIS_TESTS

if importlib.util.find_spec("hypothesis"):
    from hypothesis import settings

    # No example database on disk and no wall-clock deadline on a shared machine.
    settings.register_profile("genoarch_annotate", database=None, deadline=None)
    settings.load_profile("genoarch_annotate")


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
        raise NetworkRefused("the genoarch_annotate tests refuse network access (GENOARCH_ALLOW_NETWORK=1 lifts this)")

    for owner, name in ((socket.socket, "connect"), (socket.socket, "connect_ex"), (socket, "create_connection"), (socket, "getaddrinfo")):
        monkeypatch.setattr(owner, name, refuse)


@pytest.fixture
def network_refused_type():
    return NetworkRefused
