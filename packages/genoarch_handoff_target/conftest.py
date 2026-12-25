"""Test setup for the package.

* Puts this package directory, the repository's `core/` and the sibling packages it imports on sys.path, so the imports work without installing
  anything (this package never copies a sibling's code).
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
SIBLINGS = (
    "genoarch_schema",
    "genoarch_prov",
    "genoarch_resources",
    "genoarch_connectors",
    "genoarch_gov",
    "genoarch_interop",
    "genoarch_qa",
    "genoarch_dossier",
    "genoarch_dag",
    "genoarch_models",
    "genoarch_phenotyping",
    "genoarch_reconcile",
    "genoarch_target",
    "genoarch_structure",
    "genoarch_compounds",
    "genoarch_safety",
    "genoarch_feasibility",
    "genoarch_landscape",
    "genoarch_translation",
    "genoarch_report",
)
for entry in reversed((PACKAGE_DIR, ROOT / "core", *(PACKAGES / name for name in SIBLINGS))):  # this package first, then core, then the siblings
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
        raise OSError("the genoarch_handoff_target tests refuse network access (GENOARCH_ALLOW_NETWORK=1 lifts this)")

    for owner, name in ((socket.socket, "connect"), (socket.socket, "connect_ex"), (socket, "create_connection"), (socket, "getaddrinfo")):
        monkeypatch.setattr(owner, name, refuse)
