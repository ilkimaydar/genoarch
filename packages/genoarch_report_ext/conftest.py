"""Test setup for the package.

* Puts this package directory, the repository's `core/` (S05 reads it through the phenotyping package) and the sibling packages it imports on
sys.path, so all of them import without being installed. The package directory goes
  last in the loop and so first on the path, which keeps this package's own `tests` package ahead of any sibling's.
* Every test runs with outgoing connections refused, unless the environment sets GENOARCH_ALLOW_NETWORK=1 (no test here needs it).
"""

import os
import socket
import sys
from pathlib import Path

import pytest

PACKAGE_DIR = Path(__file__).resolve().parent
ROOT = PACKAGE_DIR.parent.parent
SIBLING_NAMES = (
    "genoarch_prov",
    "genoarch_interop",
    "genoarch_schema",
    "genoarch_pedigree",
    "genoarch_dossier",
    "genoarch_qa",
    "genoarch_report",
    "genoarch_translation",
    "genoarch_runpolicy",
    "genoarch_annotate",
    "genoarch_evidence",
    "genoarch_reconcile",
    "genoarch_phenotyping",
    "genoarch_dag",
    "genoarch_resources",
)
for entry in [str(ROOT / "core")] + [str(PACKAGE_DIR.parent / name) for name in SIBLING_NAMES] + [str(PACKAGE_DIR)]:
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
        raise OSError("the genoarch_report_ext tests refuse network access (GENOARCH_ALLOW_NETWORK=1 lifts this)")

    for owner, name in ((socket.socket, "connect"), (socket.socket, "connect_ex"), (socket, "create_connection"), (socket, "getaddrinfo")):
        monkeypatch.setattr(owner, name, refuse)
