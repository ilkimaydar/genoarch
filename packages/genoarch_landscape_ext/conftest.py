"""Test setup for the package.

* Puts this package directory and the sibling packages that it imports on sys.path, so everything imports without being installed.
* Every test runs with outgoing connections and name lookups refused, unless the environment sets GENOARCH_ALLOW_NETWORK=1 (no test here needs it).
"""

import os
import socket
import sys
from pathlib import Path

import pytest

PACKAGE_DIR = Path(__file__).resolve().parent
SIBLINGS = ("genoarch_landscape", "genoarch_schema", "genoarch_prov", "genoarch_dag", "genoarch_resources", "genoarch_connectors", "genoarch_dossier")
for entry in [str(PACKAGE_DIR.parent / name) for name in SIBLINGS] + [str(PACKAGE_DIR)]:
    if entry not in sys.path:
        sys.path.insert(0, entry)

EXAMPLES_DIR = PACKAGE_DIR / "examples"


def network_allowed() -> bool:
    """True only when the environment explicitly opts in."""
    return os.environ.get("GENOARCH_ALLOW_NETWORK") == "1"


@pytest.fixture(autouse=True)
def _refuse_network(monkeypatch):
    """Make every outgoing connection and name lookup raise, so no test can reach the network by accident."""
    if network_allowed():
        return

    def refuse(*args, **kwargs):
        raise OSError("the genoarch_landscape_ext tests refuse network access (GENOARCH_ALLOW_NETWORK=1 lifts this)")

    for owner, name in ((socket.socket, "connect"), (socket.socket, "connect_ex"), (socket, "create_connection"), (socket, "getaddrinfo")):
        monkeypatch.setattr(owner, name, refuse)
