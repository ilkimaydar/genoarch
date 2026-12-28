"""Shared fixtures: the SYNTHETIC example files shipped in ``examples/`` and the data copied from the specification into ``tests/data``."""

import copy
import json
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parent
EXAMPLES = TESTS.parent / "examples"
DATA = TESTS / "data"


def load_example(name: str):
    return json.loads((EXAMPLES / name).read_text(encoding="utf-8"))


def load_data(name: str):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def example_input() -> dict:
    return load_example("dossier_input.synthetic.json")


@pytest.fixture
def doc(example_input) -> dict:
    """A fresh deep copy of the worked-example input that a test may change."""
    return copy.deepcopy(example_input)


@pytest.fixture(scope="session")
def block_case():
    from genoarch_translation.inputs import BlockCase

    return BlockCase.model_validate(dict(load_example("sb12_case.synthetic.json"), jurisdictions=["US", "EU"]))


@pytest.fixture(scope="session")
def snapshot():
    from genoarch_translation.inputs import CtgovSnapshot

    return CtgovSnapshot.model_validate(load_example("ctgov_snapshot.synthetic.json"))


@pytest.fixture(scope="session")
def reg_table():
    from genoarch_translation.inputs import RegulatoryTable

    return RegulatoryTable.model_validate(load_example("regulatory_pathways.dated.json"))


@pytest.fixture(scope="session")
def criteria():
    from genoarch_translation.inputs import ProgrammeCriteria

    return ProgrammeCriteria.model_validate(load_example("programme_criteria.draft.json"))


@pytest.fixture(scope="session")
def dossier(example_input):
    from genoarch_translation import assemble_from_dict

    return assemble_from_dict(example_input)


@pytest.fixture(scope="session")
def fresh_interpreter(tmp_path_factory):
    """One fresh interpreter (isolated mode, a fixed hash seed) that compares ``sys.modules`` before and after importing the package, then runs the
    command line on the worked example. Shared by the no-network test and the hash-seed test so that only one process is started."""
    import json
    import subprocess
    import sys

    package = TESTS.parent
    target = tmp_path_factory.mktemp("fresh") / "out.json"
    code = (
        "import json, sys\n"
        "sys.path[:0] = %r\n"
        "before = set(sys.modules)\n"
        "import genoarch_translation, genoarch_translation.__main__\n"
        "added = set(sys.modules) - before\n"
        "net = ('http.client', 'urllib.request', 'ftplib', 'smtplib', 'ssl', 'socketserver')\n"
        "found = sorted(m for m in added if m in net or m.split('.')[0] in ('requests', 'httpx', 'aiohttp'))\n"
        "from genoarch_translation.__main__ import main\n"
        "code = main([%r, '--json', %r])\n"
        "print(json.dumps({'network_modules_added': found, 'exit': code}))\n"
    ) % (
        [str(package), *(str(package.parent / s) for s in ("genoarch_schema", "genoarch_prov", "genoarch_resources"))],
        str(EXAMPLES / "dossier_input.synthetic.json"),
        str(target),
    )
    out = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, check=True, timeout=180, env={"PYTHONHASHSEED": "4242"})
    result = json.loads(out.stdout.strip().splitlines()[-1])
    result["output"] = target.read_bytes()
    return result
