"""Helpers for the cross-module checks of the integration branch (INT01).

The package directories are put on ``sys.path`` here, as each package's own ``conftest.py`` does for its own tests. The checks read the
modules; they never edit them. Every shim in these tests is marked SHIM and listed in docs/impl/INT01/INTEGRATION_REPORT.md as an
interface gap that the module owners must close. All data is SYNTHETIC; nothing here touches the network.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PACKAGES = ROOT / "packages"
PACKAGE_NAMES = (
    "genoarch_schema",
    "genoarch_phenotyping",
    "genoarch_dag",
    "genoarch_prov",
    "genoarch_resources",
    "genoarch_connectors",
    "genoarch_dossier",
)
FIXTURES = ROOT / "tests" / "fixtures" / "intake"


def add_package_paths() -> None:
    """Put every package directory on sys.path once."""
    for name in PACKAGE_NAMES:
        path = str(PACKAGES / name)
        if path not in sys.path:
            sys.path.append(path)


add_package_paths()
