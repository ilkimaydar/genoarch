"""Test setup for the package.

* Puts this package directory and the sibling `genoarch_schema` package on sys.path so both import without installing.
* Every test runs with outgoing connections refused, unless the environment sets GENOARCH_ALLOW_NETWORK=1 (no test here needs it).
* Tests that read the spec-owned example files skip unless GENOARCH_SPEC_DIR names the `plan/stages` directory; when it names another
  folder (one that lacks a file or folder these tests read) they skip with one sentence that names the folder they expect (VER26-002).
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
for entry in (PACKAGE_DIR, PACKAGE_DIR.parent / "genoarch_schema"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

HYPOTHESIS_TESTS = ["tests/test_properties.py", "tests/test_golden_properties.py"]
collect_ignore = [] if importlib.util.find_spec("hypothesis") else HYPOTHESIS_TESTS

if importlib.util.find_spec("hypothesis"):
    from hypothesis import HealthCheck, settings

    settings.register_profile("qa", derandomize=True, deadline=None, max_examples=200, suppress_health_check=[HealthCheck.too_slow])
    settings.load_profile("qa")


def network_allowed() -> bool:
    """True only when the environment explicitly opts in."""
    return os.environ.get("GENOARCH_ALLOW_NETWORK") == "1"


@pytest.fixture(autouse=True)
def _refuse_network(monkeypatch):
    """Make every outgoing connection and name lookup raise, so no test can reach the network by accident."""
    if network_allowed():
        return

    def refuse(*args, **kwargs):
        raise OSError("the genoarch_qa tests refuse network access (GENOARCH_ALLOW_NETWORK=1 lifts this)")

    for owner, name in ((socket.socket, "connect"), (socket.socket, "connect_ex"), (socket, "create_connection"), (socket, "getaddrinfo")):
        monkeypatch.setattr(owner, name, refuse)


# The example folders of the stages folder that the spec-gated tests read: SL10's own examples and the T1 runner's six example folders.
SPEC_EXAMPLE_FOLDERS = ("SL10_examples", "S03_examples", "S04_examples", "S09_examples", "S13_examples", "S14_examples", "S15_examples")
EXPECTED_FOLDER = "the stages folder of the plan (the folder that holds the S01 to S15 and SL10 specs and their example folders)"


def spec_skip_reason(value: "str | None") -> "str | None":
    """One sentence on why the spec-gated tests cannot run, or None when `value` names a folder that holds everything they read.

    The sentence names the folder the tests expect and the first entry the given folder lacks; it never repeats the text that was typed.
    """
    if not value:
        return f"GENOARCH_SPEC_DIR is not set; this test reads the spec-owned example files and expects it to name {EXPECTED_FOLDER}"
    root = Path(value)
    if not root.is_dir():
        return f"GENOARCH_SPEC_DIR is not a folder; this test reads the spec-owned example files and expects it to name {EXPECTED_FOLDER}"
    from genoarch_qa.registry import load_registry

    for name in (*SPEC_EXAMPLE_FOLDERS, *(info.file for info in load_registry().sources.values())):
        if not (root / name).exists():
            return f"GENOARCH_SPEC_DIR names a folder without {name}; this test expects it to name {EXPECTED_FOLDER}"
    return None


@pytest.fixture(scope="session")
def spec_root() -> Path:
    """The spec directory (`plan/stages`); skips the test, with one sentence that names the folder it expects, when GENOARCH_SPEC_DIR is unset or wrong."""
    reason = spec_skip_reason(os.environ.get("GENOARCH_SPEC_DIR"))
    if reason is not None:
        pytest.skip(reason)
    return Path(os.environ["GENOARCH_SPEC_DIR"])
