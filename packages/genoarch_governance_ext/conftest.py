"""Test setup for the package.

* Puts this package directory and the sibling packages it imports (`genoarch_schema`, `genoarch_gov`, `genoarch_resources`) on sys.path, so every
  import works without installing anything.
* Every test runs with outgoing connections and name lookups refused, unless the environment sets GENOARCH_ALLOW_NETWORK=1 (no test here needs it).
* The hypothesis property tests are skipped at collection time when hypothesis is not installed; they run without an example database and
  with a fixed derivation, so a run writes no files and repeats exactly.
* `GENOARCH_SPEC_DIR` (optional): a folder that holds the SF1 and SF2 example files; the tests that compare a fixture with its original read
  it, and skip when it is unset or its folder has no SF1_examples or SF2_examples.
"""

import importlib.util
import os
import socket
import sys
from pathlib import Path

import pytest

PACKAGE_DIR = Path(__file__).resolve().parent
SIBLINGS = ("genoarch_schema", "genoarch_gov", "genoarch_resources")
for directory in (*(str(PACKAGE_DIR.parent / name) for name in SIBLINGS), str(PACKAGE_DIR)):
    if directory not in sys.path:
        sys.path.insert(0, directory)

HYPOTHESIS_TESTS = ["tests/test_properties.py"]
collect_ignore = [] if importlib.util.find_spec("hypothesis") else HYPOTHESIS_TESTS

if importlib.util.find_spec("hypothesis"):
    from hypothesis import HealthCheck, settings

    settings.register_profile("genoarch_governance_ext", database=None, derandomize=True, deadline=None, suppress_health_check=[HealthCheck.too_slow])
    settings.load_profile("genoarch_governance_ext")


def network_allowed() -> bool:
    """True only when the environment explicitly opts in."""
    return os.environ.get("GENOARCH_ALLOW_NETWORK") == "1"


@pytest.fixture(autouse=True)
def _refuse_network(monkeypatch):
    """Make every outgoing connection and name lookup raise, so no test can reach the network by accident."""
    if network_allowed():
        return

    def refuse(*args, **kwargs):
        raise OSError("the genoarch_governance_ext tests refuse network access (GENOARCH_ALLOW_NETWORK=1 lifts this)")

    for owner, name in ((socket.socket, "connect"), (socket.socket, "connect_ex"), (socket, "create_connection"), (socket, "getaddrinfo")):
        monkeypatch.setattr(owner, name, refuse)
