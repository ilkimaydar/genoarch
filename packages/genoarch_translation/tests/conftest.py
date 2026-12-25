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
