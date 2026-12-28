"""Helpers for the end-to-end walk and the cross-module checks of the second integration branch (INT02).

The package directories are put on ``sys.path`` here, as each package's own ``conftest.py`` does for its own tests. The checks read the
modules; they never edit them. Every shim in these tests is marked SHIM and is listed in docs/impl/INT02/INTEGRATION_REPORT.md as an
interface gap that the module owners must close. All data is SYNTHETIC; nothing here touches the network.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PACKAGES = ROOT / "packages"
PACKAGE_NAMES = (
    "genoarch_schema",
    "genoarch_dag",
    "genoarch_prov",
    "genoarch_resources",
    "genoarch_connectors",
    "genoarch_dossier",
    "genoarch_gov",
    "genoarch_privacy",
    "genoarch_interop",
    "genoarch_intake",
    "genoarch_qa",
    "genoarch_models",
)
FIXTURES = ROOT / "tests" / "fixtures" / "intake"
GOV_EXAMPLES = PACKAGES / "genoarch_gov" / "examples" / "sf1_cgr"
REGISTER_SEED = PACKAGES / "genoarch_resources" / "seed"
CONNECTOR_FIXTURES = PACKAGES / "genoarch_connectors" / "fixtures"


def add_package_paths() -> None:
    """Put every package directory on sys.path once."""
    for name in PACKAGE_NAMES:
        path = str(PACKAGES / name)
        if path not in sys.path:
            sys.path.append(path)


add_package_paths()
