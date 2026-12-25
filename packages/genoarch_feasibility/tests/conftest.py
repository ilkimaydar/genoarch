"""Fixtures shared by the tests (the example bundle is built once per session; tests copy before they change anything)."""

import copy

import pytest

from . import builders as B
from .helpers import notes_by_target, run_bundle_parts


@pytest.fixture(scope="session")
def _bundle():
    return B.make_example()


@pytest.fixture
def bundle(_bundle):
    """A deep copy of the example bundle: request, replay fixtures and regulatory table."""
    return copy.deepcopy(_bundle)


@pytest.fixture(scope="session")
def example_run(_bundle):
    """(result, source) of the seven-target example, run once."""
    return run_bundle_parts(copy.deepcopy(_bundle))


@pytest.fixture(scope="session")
def notes(example_run):
    """The example notes as plain JSON values, by target id."""
    return notes_by_target(example_run[0])
