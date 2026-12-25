"""Test setup for the package.

* Puts this package directory and the sibling packages it imports on sys.path, so every import works without installing anything.
* The hypothesis property tests are skipped at collection time when hypothesis is not installed.
* Every test runs with outgoing connections refused, unless the environment sets GENOARCH_ALLOW_NETWORK=1 (no test here needs it).
* Hypothesis runs without its example database and with a fixed derivation, so a run writes no files and repeats exactly.
* Tests that read the spec-owned example folders take GENOARCH_SPEC_DIR (the directory that holds the stage specs) and skip when it is unset.
"""

import importlib.util
import os
import socket
import sys
from pathlib import Path

import pytest

PACKAGE_DIR = Path(__file__).resolve().parent
SIBLINGS = ("genoarch_schema", "genoarch_dag", "genoarch_qa", "genoarch_resources")
for directory in [str(PACKAGE_DIR.parent / name) for name in SIBLINGS] + [str(PACKAGE_DIR)]:
    if directory not in sys.path:
        sys.path.insert(0, directory)

HYPOTHESIS_TESTS = ["tests/test_properties.py"]
collect_ignore = [] if importlib.util.find_spec("hypothesis") else HYPOTHESIS_TESTS

if importlib.util.find_spec("hypothesis"):
    from hypothesis import HealthCheck, settings

    settings.register_profile("release_gate", database=None, derandomize=True, deadline=None, max_examples=60, suppress_health_check=[HealthCheck.too_slow])
    settings.load_profile("release_gate")


def network_allowed() -> bool:
    """True only when the environment explicitly opts in."""
    return os.environ.get("GENOARCH_ALLOW_NETWORK") == "1"


@pytest.fixture(autouse=True)
def _refuse_network(monkeypatch):
    """Make every outgoing connection and name lookup raise, so no test can reach the network by accident."""
    if network_allowed():
        return

    def refuse(*args, **kwargs):
        raise OSError("the genoarch_release_gate tests refuse network access (GENOARCH_ALLOW_NETWORK=1 lifts this)")

    for owner, name in ((socket.socket, "connect"), (socket.socket, "connect_ex"), (socket, "create_connection"), (socket, "getaddrinfo")):
        monkeypatch.setattr(owner, name, refuse)


@pytest.fixture(scope="session")
def spec_root() -> Path:
    """The spec directory; skips the test when GENOARCH_SPEC_DIR is not set."""
    value = os.environ.get("GENOARCH_SPEC_DIR")
    if not value or not Path(value).is_dir():
        pytest.skip("GENOARCH_SPEC_DIR is not set; this test reads the spec-owned example files")
    return Path(value)
