"""Test setup for the package.

* Puts this package directory (first), the repository's `core/` and the sibling packages it imports on sys.path, so the imports work without
  installing anything.
* Every test runs with outgoing connections refused, unless the environment sets GENOARCH_ALLOW_NETWORK=1 (no test here needs it).
* The property tests need hypothesis and are skipped without it; its cache directory is moved to a throwaway folder so that no run leaves a file here.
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
PACKAGES = PACKAGE_DIR.parent
ROOT = PACKAGES.parent
SIBLINGS = (
    "genoarch_schema", "genoarch_intake", "genoarch_phenotyping", "genoarch_annotate", "genoarch_variants", "genoarch_reconcile", "genoarch_routing",
    "genoarch_interop", "genoarch_prov", "genoarch_dag", "genoarch_resources", "genoarch_gov", "genoarch_privacy",
)
for entry in reversed((PACKAGE_DIR, ROOT / "core", *(PACKAGES / name for name in SIBLINGS))):  # this package first, then core, then the siblings
    if entry.is_dir() and str(entry) not in sys.path:
        sys.path.insert(0, str(entry))


if importlib.util.find_spec("hypothesis"):
    from hypothesis.configuration import set_hypothesis_home_dir

    _HYPOTHESIS_HOME = tempfile.mkdtemp(prefix="genoarch-intake-ext-")
    set_hypothesis_home_dir(_HYPOTHESIS_HOME)
    atexit.register(shutil.rmtree, _HYPOTHESIS_HOME, ignore_errors=True)


def network_allowed() -> bool:
    """True only when the environment explicitly opts in."""
    return os.environ.get("GENOARCH_ALLOW_NETWORK") == "1"


@pytest.fixture(autouse=True)
def _refuse_network(monkeypatch):
    """Make every outgoing connection and name lookup raise, so no test can reach the network by accident."""
    if network_allowed():
        return

    def refuse(*args, **kwargs):
        raise OSError("the genoarch_intake_ext tests refuse network access (GENOARCH_ALLOW_NETWORK=1 lifts this)")

    for owner, name in ((socket.socket, "connect"), (socket.socket, "connect_ex"), (socket, "create_connection"), (socket, "getaddrinfo")):
        monkeypatch.setattr(owner, name, refuse)
