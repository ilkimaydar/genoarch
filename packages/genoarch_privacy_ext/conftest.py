"""Test setup for the package.

* Puts this package directory and the sibling packages it imports (`genoarch_schema`, `genoarch_privacy`, `genoarch_gov`, `genoarch_prov`,
  `genoarch_variants`, `genoarch_routing`, `genoarch_interop`, `genoarch_resources`) on sys.path, so
  nothing needs installing.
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
SIBLINGS = (
    "genoarch_schema",
    "genoarch_privacy",
    "genoarch_gov",
    "genoarch_prov",
    "genoarch_variants",
    "genoarch_routing",
    "genoarch_interop",
    "genoarch_resources",
)
for _path in (PACKAGE_DIR, *(PACKAGE_DIR.parent / name for name in SIBLINGS)):
    if _path.is_dir() and str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

HYPOTHESIS_TESTS = ["tests/test_properties.py"]
collect_ignore = [] if importlib.util.find_spec("hypothesis") else HYPOTHESIS_TESTS


def network_allowed() -> bool:
    """True only when the environment explicitly opts in."""
    return os.environ.get("GENOARCH_ALLOW_NETWORK") == "1"


@pytest.fixture(autouse=True)
def _refuse_network(monkeypatch):
    """Make every outgoing connection and name lookup raise, so no test can reach the network by accident."""
    if network_allowed():
        return

    def refuse(*args, **kwargs):
        raise OSError("the genoarch_privacy_ext tests refuse network access (GENOARCH_ALLOW_NETWORK=1 lifts this)")

    for owner, name in ((socket.socket, "connect"), (socket.socket, "connect_ex"), (socket, "create_connection"), (socket, "getaddrinfo")):
        monkeypatch.setattr(owner, name, refuse)
