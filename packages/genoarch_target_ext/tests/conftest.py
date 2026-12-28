"""Shared fixtures: the worked-example document, the IMP39 outputs for its bundle, and a SYNTHETIC replay transport."""

import json
from pathlib import Path

import pytest

PACKAGE_DIR = Path(__file__).resolve().parent.parent
EXAMPLES = PACKAGE_DIR / "examples"
FIXTURES = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture(scope="session")
def example_doc():
    return json.loads((EXAMPLES / "worked_example.synthetic.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def s09_outputs(example_doc):
    from genoarch_target import CaseBundle, assess_bundle

    return [a.output for a in assess_bundle(CaseBundle.model_validate(example_doc["s09_bundle"]))]


@pytest.fixture()
def transport():
    from genoarch_connectors.transports import ReplayTransport
    from genoarch_target_ext import synthetic

    return ReplayTransport(synthetic.fixture_set())
