"""Test setup for the package.

* Puts this package directory and the sibling packages it imports on sys.path, so every import works without installing anything.
* The hypothesis property tests are skipped at collection time when hypothesis is not installed; when it is, at most 50 examples run per test with a
  fixed derivation, no example database and no wall-clock deadline, so a run repeats exactly. Its cache directory is a temporary one removed at exit.
* Every test runs with outgoing connections refused, unless the environment sets GENOARCH_ALLOW_NETWORK=1 (no test here needs it).
"""

import atexit
import importlib.util
import os
import shutil
import socket
import sys
import tempfile
from pathlib import Path

import pytest

PACKAGE_DIR = Path(__file__).resolve().parent
SIBLINGS = (
    "genoarch_schema",
    "genoarch_interop",
    "genoarch_prov",
    "genoarch_resources",
    "genoarch_connectors",
    "genoarch_evidence",
    "genoarch_curation",
    "genoarch_gov",
    "genoarch_privacy",
    "genoarch_review",
)
for directory in [str(PACKAGE_DIR.parent / name) for name in reversed(SIBLINGS)] + [str(PACKAGE_DIR)]:
    if directory not in sys.path:
        sys.path.insert(0, directory)

HYPOTHESIS_TESTS = ["tests/test_properties.py"]
collect_ignore = [] if importlib.util.find_spec("hypothesis") else HYPOTHESIS_TESTS

if importlib.util.find_spec("hypothesis"):
    from hypothesis import HealthCheck, configuration, settings

    _hypothesis_home = tempfile.mkdtemp(prefix="genoarch_evidence_ext_hypothesis_")
    atexit.register(shutil.rmtree, _hypothesis_home, ignore_errors=True)
    configuration.set_hypothesis_home_dir(_hypothesis_home)
    settings.register_profile(
        "genoarch_evidence_ext", database=None, derandomize=True, deadline=None, max_examples=50, suppress_health_check=[HealthCheck.too_slow]
    )
    settings.load_profile("genoarch_evidence_ext")


def network_allowed() -> bool:
    """True only when the environment explicitly opts in."""
    return os.environ.get("GENOARCH_ALLOW_NETWORK") == "1"


@pytest.fixture(autouse=True)
def _refuse_network(monkeypatch):
    """Make every outgoing connection and name lookup raise, so no test can reach the network by accident."""
    if network_allowed():
        return

    def refuse(*args, **kwargs):
        raise OSError("the genoarch_evidence_ext tests refuse network access (GENOARCH_ALLOW_NETWORK=1 lifts this)")

    for owner, name in ((socket.socket, "connect"), (socket.socket, "connect_ex"), (socket, "create_connection"), (socket, "getaddrinfo")):
        monkeypatch.setattr(owner, name, refuse)
