"""Test setup for the package.

* Puts this package directory and the sibling packages it imports (schema, prov, resources, connectors, interop) on sys.path, so every import works
  without installing anything.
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
PACKAGES = PACKAGE_DIR.parent
SIBLINGS = ("genoarch_schema", "genoarch_prov", "genoarch_resources", "genoarch_connectors", "genoarch_interop")
for entry in reversed((PACKAGE_DIR, *(PACKAGES / name for name in SIBLINGS))):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

HYPOTHESIS_TESTS = ["tests/test_mech_properties.py"]
collect_ignore = [] if importlib.util.find_spec("hypothesis") else HYPOTHESIS_TESTS


if importlib.util.find_spec("hypothesis"):
    from hypothesis import settings

    # No example database on disk (it would put a `.hypothesis` directory in the package), and no wall-clock deadline on a shared machine.
    settings.register_profile("genoarch", database=None, deadline=None, max_examples=60)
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
        raise OSError("the genoarch_mechanism tests refuse network access (GENOARCH_ALLOW_NETWORK=1 lifts this)")

    for owner, name in ((socket.socket, "connect"), (socket.socket, "connect_ex"), (socket, "create_connection"), (socket, "getaddrinfo")):
        monkeypatch.setattr(owner, name, refuse)
