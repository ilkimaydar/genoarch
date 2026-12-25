"""Test setup for the package.

* Puts this package directory and the sibling packages it imports on sys.path, so everything imports without installing.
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
SIBLINGS = (
    "genoarch_variants",
    "genoarch_schema",
    "genoarch_prov",
    "genoarch_resources",
    "genoarch_interop",
    "genoarch_gov",
    "genoarch_privacy",
    "genoarch_report",
    "genoarch_qa",
    "genoarch_dossier",
)
for entry in [str(PACKAGE_DIR.parent / name) for name in SIBLINGS] + [str(PACKAGE_DIR)]:
    if entry not in sys.path:
        sys.path.insert(0, entry)

HYPOTHESIS_TESTS = ["tests/test_properties.py"]
collect_ignore = [] if importlib.util.find_spec("hypothesis") else HYPOTHESIS_TESTS

if importlib.util.find_spec("hypothesis"):
    from hypothesis import settings

    # No example database on disk and no wall-clock deadline on a shared machine.
    settings.register_profile("genoarch", database=None, deadline=None, max_examples=40)
    settings.load_profile("genoarch")


class NetworkRefused(OSError):
    """The guard's own exception, so a test can tell a refusal by the guard from a timeout or an unreachable host (VER11-014)."""


@pytest.fixture
def network_refused_type():
    return NetworkRefused


def network_allowed() -> bool:
    """True only when the environment explicitly opts in."""
    return os.environ.get("GENOARCH_ALLOW_NETWORK") == "1"


@pytest.fixture(autouse=True)
def _refuse_network(monkeypatch):
    """Make every outgoing connection and name lookup raise, so no test can reach the network by accident."""
    if network_allowed():
        return

    def refuse(*args, **kwargs):
        raise NetworkRefused("the genoarch_variants_ext tests refuse network access (GENOARCH_ALLOW_NETWORK=1 lifts this)")

    for owner, name in ((socket.socket, "connect"), (socket.socket, "connect_ex"), (socket, "create_connection"), (socket, "getaddrinfo")):
        monkeypatch.setattr(owner, name, refuse)
