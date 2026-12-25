"""Test setup for the package.

* Puts this package, the repository's `core/` and the sibling packages it imports on sys.path, so the imports work without installing anything.
* Every test runs with outgoing connections refused, unless the environment sets GENOARCH_ALLOW_NETWORK=1 (no test here needs it).
* The hypothesis property tests are skipped at collection time when hypothesis is not installed.
* Session fixtures: the mini engine (the repository's 18-term fixture), the real engine (skipped when the index is not built), and the proposer and
  normaliser built on each.
* A test that must read a specification folder takes GENOARCH_SPEC_DIR and skips when it is unset.
"""
import importlib.util
import json
import os
import socket
import sys
from pathlib import Path

import pytest

PACKAGE_DIR = Path(__file__).resolve().parent
PACKAGES = PACKAGE_DIR.parent
ROOT = PACKAGES.parent
SIBLINGS = (
    "genoarch_schema", "genoarch_phenotyping", "genoarch_prov", "genoarch_dag", "genoarch_resources", "genoarch_reconcile", "genoarch_interop",
)
for entry in reversed((PACKAGE_DIR, ROOT / "core", *(PACKAGES / name for name in SIBLINGS))):  # this package first, then core, then the siblings
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from genoarch_core.engine import Engine  # noqa: E402
from genoarch_core.index_io import read_index, write_index  # noqa: E402
from genoarch_core.knowledge import KnowledgeBase  # noqa: E402
from genoarch_phenotyping import GateCalibration, LexicalProposer, Normaliser  # noqa: E402

MINI = ROOT / "tests" / "fixtures" / "mini"
REAL_INDEX = ROOT / "web" / "data" / "index.json.gz"
REAL_CAL = ROOT / "web" / "data" / "calibration.json"
FIXTURES = PACKAGE_DIR / "tests" / "fixtures"
MINI_CAL = {"default_mode": "blended", "default_universe": "all",
            "params": {"blended": {"all": {"T": 0.5, "beta": 0.5, "w": 0.1}, "omim": {"T": 0.5, "beta": 0.5, "w": 0.1}}},
            "constants": {"null_samples": 40, "hyp_min_ic": 1.0, "eig_min_ic": 0.0, "hyp_top_diseases": 1}}
HYPOTHESIS_TESTS = ["tests/test_ext_properties.py"]
collect_ignore = [] if importlib.util.find_spec("hypothesis") else HYPOTHESIS_TESTS

if importlib.util.find_spec("hypothesis"):
    from hypothesis import settings

    # No example database on disk and no wall-clock deadline on a shared machine.
    settings.register_profile("genoarch_ext", database=None, deadline=None)
    settings.load_profile("genoarch_ext")


def network_allowed() -> bool:
    """True only when the environment explicitly opts in."""
    return os.environ.get("GENOARCH_ALLOW_NETWORK") == "1"


@pytest.fixture(autouse=True)
def _refuse_network(monkeypatch):
    """Make every outgoing connection and name lookup raise, so no test can reach the network by accident."""
    if network_allowed():
        return

    def refuse(*args, **kwargs):
        raise OSError("the genoarch_phenotyping_ext tests refuse network access (GENOARCH_ALLOW_NETWORK=1 lifts this)")

    for owner, name in ((socket.socket, "connect"), (socket.socket, "connect_ex"), (socket, "create_connection"), (socket, "getaddrinfo")):
        monkeypatch.setattr(owner, name, refuse)


@pytest.fixture(scope="session")
def mini_index_path(tmp_path_factory):
    kb = KnowledgeBase.from_hpo_files(MINI)
    path = tmp_path_factory.mktemp("index") / "index.json.gz"
    write_index(kb, path)
    return path


@pytest.fixture(scope="session")
def mini_engine(mini_index_path):
    return Engine(read_index(mini_index_path), MINI_CAL)


@pytest.fixture(scope="session")
def real_engine():
    if not REAL_INDEX.exists():
        pytest.skip("real index not built (run make index)")
    cal = json.loads(REAL_CAL.read_text()) if REAL_CAL.exists() else {}
    return Engine(read_index(REAL_INDEX), cal)


@pytest.fixture(scope="session")
def real_index_path():
    if not REAL_INDEX.exists():
        pytest.skip("real index not built (run make index)")
    return REAL_INDEX


@pytest.fixture(scope="session")
def mini_proposer(mini_engine):
    return LexicalProposer.from_kb(mini_engine.kb)


@pytest.fixture(scope="session")
def real_proposer(real_engine):
    return LexicalProposer.from_kb(real_engine.kb)


@pytest.fixture(scope="session")
def mini_normaliser(mini_engine):
    return Normaliser(mini_engine)


@pytest.fixture(scope="session")
def real_normaliser(real_engine):
    return Normaliser(real_engine)


@pytest.fixture(scope="session")
def synthetic_calibration():
    """The synthetic gate calibration of the phenotyping package's golden tests (a copy with its SYNTHETIC label), not a calibration run."""
    return GateCalibration.from_dict(json.loads((FIXTURES / "synthetic_calibration.json").read_text(encoding="utf-8")))
