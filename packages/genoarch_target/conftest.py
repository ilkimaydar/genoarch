"""Test setup for the package.

* Puts this package directory and the sibling packages it imports (`genoarch_schema`, `genoarch_prov`, `genoarch_resources`, and
  `genoarch_connectors` for one cross-check test) on sys.path, so they import without being installed.
* Every test runs with outgoing connections refused, unless the environment sets GENOARCH_ALLOW_NETWORK=1 (no test here needs it).
* The hypothesis property tests are skipped at collection time when hypothesis is not installed.
"""

import importlib.util
import os
import socket
import sys
from pathlib import Path

import pytest

PACKAGE_DIR = Path(__file__).resolve().parent
SIBLINGS = [PACKAGE_DIR.parent / name for name in ("genoarch_schema", "genoarch_prov", "genoarch_resources", "genoarch_connectors")]
for entry in [str(path) for path in SIBLINGS] + [str(PACKAGE_DIR)]:
    if entry not in sys.path:
        sys.path.insert(0, entry)

collect_ignore = [] if importlib.util.find_spec("hypothesis") else ["tests/test_properties.py"]

if importlib.util.find_spec("hypothesis"):
    from hypothesis import settings

    # No example database on disk (it would put a `.hypothesis` directory in the package), and no wall-clock deadline on a shared machine.
    settings.register_profile("genoarch_target", database=None, deadline=None, max_examples=60)
    settings.load_profile("genoarch_target")


def network_allowed() -> bool:
    """True only when the environment explicitly opts in."""
    return os.environ.get("GENOARCH_ALLOW_NETWORK") == "1"


@pytest.fixture(autouse=True)
def _refuse_network(monkeypatch):
    """Make every outgoing connection and name lookup raise, so no test can reach the network by accident."""
    if network_allowed():
        return

    def refuse(*args, **kwargs):
        raise OSError("the genoarch_target tests refuse network access (GENOARCH_ALLOW_NETWORK=1 lifts this)")

    for owner, name in ((socket.socket, "connect"), (socket.socket, "connect_ex"), (socket, "create_connection"), (socket, "getaddrinfo")):
        monkeypatch.setattr(owner, name, refuse)
