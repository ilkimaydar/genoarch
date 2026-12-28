"""Test setup for the package.

* Puts this package directory, the sibling packages it imports and the repository's `core/` (numpy only; used by one optional replay test) on sys.path.
* Every test runs with outgoing connections refused, unless GENOARCH_ALLOW_NETWORK=1 is set (no test here needs it).
* Tests that read the spec-owned example files skip unless GENOARCH_SPEC_DIR names the `plan/stages` directory.
* Hypothesis runs derandomised with no deadline, so a failure reproduces and a slow machine does not fail a test.
"""

from __future__ import annotations

import importlib.util
import os
import socket
import sys
from pathlib import Path

import pytest

PACKAGE_DIR = Path(__file__).resolve().parent
PACKAGES = PACKAGE_DIR.parent
REPO_ROOT = PACKAGES.parent
for entry in (
    PACKAGE_DIR,
    PACKAGES / "genoarch_schema",
    PACKAGES / "genoarch_qa",
    PACKAGES / "genoarch_prov",
    PACKAGES / "genoarch_dag",
    PACKAGES / "genoarch_resources",
    REPO_ROOT / "core",
):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

HYPOTHESIS_TESTS = ["tests/test_properties.py"]
collect_ignore = [] if importlib.util.find_spec("hypothesis") else HYPOTHESIS_TESTS

if importlib.util.find_spec("hypothesis"):
    from hypothesis import HealthCheck, settings

    settings.register_profile("training", derandomize=True, deadline=None, max_examples=100, database=None, suppress_health_check=[HealthCheck.too_slow])
    settings.load_profile("training")


def network_allowed() -> bool:
    """True only when the environment explicitly opts in."""
    return os.environ.get("GENOARCH_ALLOW_NETWORK") == "1"


def spec_dir() -> "Path | None":
    """The directory that holds the stage specs and their example folders, or None when the environment does not name one."""
    value = os.environ.get("GENOARCH_SPEC_DIR")
    if not value:
        return None
    path = Path(value)
    return path if path.is_dir() else None


@pytest.fixture(autouse=True)
def _refuse_network(monkeypatch):
    """Make every outgoing connection and name lookup raise, so no test can reach the network by accident."""
    if network_allowed():
        return

    def refuse(*args, **kwargs):
        raise OSError("the genoarch_training tests refuse network access (GENOARCH_ALLOW_NETWORK=1 lifts this)")

    for owner, name in ((socket.socket, "connect"), (socket.socket, "connect_ex"), (socket, "create_connection"), (socket, "getaddrinfo")):
        monkeypatch.setattr(owner, name, refuse)


@pytest.fixture(scope="session")
def spec_root() -> Path:
    """The spec directory (`plan/stages`); skips the test when GENOARCH_SPEC_DIR is not set."""
    root = spec_dir()
    if root is None:
        pytest.skip("GENOARCH_SPEC_DIR is not set; this test reads the spec-owned example files")
    return root


@pytest.fixture(scope="session")
def repo_root() -> Path:
    """The repository root (two levels above the package directory)."""
    return REPO_ROOT
