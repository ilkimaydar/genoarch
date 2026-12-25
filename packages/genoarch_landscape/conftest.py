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
SIBLINGS = ("genoarch_schema", "genoarch_prov", "genoarch_dag", "genoarch_resources", "genoarch_connectors", "genoarch_dossier")
for entry in [str(PACKAGE_DIR.parent / name) for name in SIBLINGS] + [str(PACKAGE_DIR)]:
    if entry not in sys.path:
        sys.path.insert(0, entry)


def network_allowed() -> bool:
    """True only when the environment explicitly opts in."""
    return os.environ.get("GENOARCH_ALLOW_NETWORK") == "1"


@pytest.fixture(autouse=True)
def _refuse_network(monkeypatch):
    """Make every outgoing connection and name lookup raise, so no test can reach the network by accident."""
    if network_allowed():
        return

    def refuse(*args, **kwargs):
        raise OSError("the genoarch_landscape tests refuse network access (GENOARCH_ALLOW_NETWORK=1 lifts this)")

    for owner, name in ((socket.socket, "connect"), (socket.socket, "connect_ex"), (socket, "create_connection"), (socket, "getaddrinfo")):
        monkeypatch.setattr(owner, name, refuse)


SPEC_DIR = PACKAGE_DIR / "tests" / "spec_examples"
EXAMPLES_DIR = PACKAGE_DIR / "examples"


@pytest.fixture(scope="session")
def spec():
    """The SYNTHETIC worked example of the spec (copied unchanged into tests/spec_examples)."""
    import json

    return json.loads((SPEC_DIR / "S21_worked_example.synthetic.json").read_text(encoding="utf-8"))


@pytest.fixture()
def fixture_data():
    """A fresh copy of the injected replay fixture (SYNTHETIC) for each test, so a test may change it."""
    from genoarch_landscape import synthetic

    return synthetic.replay_fixture()


@pytest.fixture()
def sources(fixture_data):
    from genoarch_landscape.sources import ReplaySources

    return ReplaySources(fixture_data)


@pytest.fixture()
def landscape_input():
    from genoarch_landscape import synthetic

    return synthetic.landscape_input()


@pytest.fixture()
def population_input():
    from genoarch_landscape import synthetic

    return synthetic.population_input()
