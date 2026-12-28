"""Test setup for the package.

* Puts this package directory and the sibling packages it imports on sys.path, so they import without being installed.
* Every test runs with outgoing connections refused, unless the environment sets GENOARCH_ALLOW_NETWORK=1 (no test here needs it).
"""

import os
import socket
import sys
from pathlib import Path

import pytest

PACKAGE_DIR = Path(__file__).resolve().parent
SIBLINGS = ("genoarch_translation", "genoarch_connectors", "genoarch_resources", "genoarch_prov", "genoarch_schema")
for sibling in SIBLINGS:
    entry = str(PACKAGE_DIR.parent / sibling)
    if entry not in sys.path:
        sys.path.insert(0, entry)
if str(PACKAGE_DIR) not in sys.path:
    sys.path.insert(0, str(PACKAGE_DIR))


def network_allowed() -> bool:
    """True only when the environment explicitly opts in."""
    return os.environ.get("GENOARCH_ALLOW_NETWORK") == "1"


@pytest.fixture(autouse=True)
def _refuse_network(monkeypatch):
    """Make every outgoing connection and name lookup raise, so no test can reach the network by accident."""
    if network_allowed():
        return

    def refuse(*args, **kwargs):
        raise OSError("the genoarch_dossier_blocks_ext tests refuse network access (GENOARCH_ALLOW_NETWORK=1 lifts this)")

    for owner, name in ((socket.socket, "connect"), (socket.socket, "connect_ex"), (socket, "create_connection"), (socket, "getaddrinfo")):
        monkeypatch.setattr(owner, name, refuse)


@pytest.fixture(scope="session")
def examples_dir() -> Path:
    return PACKAGE_DIR / "examples"


@pytest.fixture(scope="session")
def data(examples_dir):
    from genoarch_dossier_blocks_ext.acceptance import ExampleData

    return ExampleData.from_directory(examples_dir / "data")


@pytest.fixture()
def case(data):
    return data.block_case()
