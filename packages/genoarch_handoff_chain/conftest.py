"""Test setup for the package.

* Puts this package, the repository's `core/` and every sibling package on sys.path, so the imports work without installing anything (the stage packages
  import each other: genoarch_variants needs genoarch_gov and genoarch_privacy, genoarch_phenotyping needs core/).
* Every test runs with outgoing connections refused, unless the environment sets GENOARCH_ALLOW_NETWORK=1 (no test here needs it).
"""
import os
import socket
import sys
from pathlib import Path

import pytest

PACKAGE_DIR = Path(__file__).resolve().parent
PACKAGES = PACKAGE_DIR.parent
ROOT = PACKAGES.parent
SIBLINGS = sorted(entry for entry in PACKAGES.iterdir() if entry != PACKAGE_DIR and (entry / entry.name).is_dir())
for entry in reversed((PACKAGE_DIR, ROOT / "core", *SIBLINGS)):  # this package first, then core, then the siblings
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))


def network_allowed() -> bool:
    """True only when the environment explicitly opts in."""
    return os.environ.get("GENOARCH_ALLOW_NETWORK") == "1"


@pytest.fixture(autouse=True)
def _refuse_network(monkeypatch):
    """Make every outgoing connection and name lookup raise, so no test can reach the network by accident."""
    if network_allowed():
        return

    def refuse(*args, **kwargs):
        raise OSError("the genoarch_handoff_chain tests refuse network access (GENOARCH_ALLOW_NETWORK=1 lifts this)")

    for owner, name in ((socket.socket, "connect"), (socket.socket, "connect_ex"), (socket, "create_connection"), (socket, "getaddrinfo")):
        monkeypatch.setattr(owner, name, refuse)
