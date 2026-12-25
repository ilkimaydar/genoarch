"""Fixtures against the specification originals.

Needs GENOARCH_SPEC_DIR (the folder that holds SF1_examples and SF2_examples); skipped when it is unset or lacks them.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from genoarch_governance_ext import SYNTHETIC_NOTICE

from tests._helpers import FIXTURES, spec_gate

SPEC = os.environ.get("GENOARCH_SPEC_DIR")
GATE = spec_gate(SPEC, "SF1_examples", "SF2_examples")
pytestmark = pytest.mark.skipif(GATE is not None, reason=GATE or "")


def test_record_examples_and_schema_are_byte_copies():
    for path in (FIXTURES / "sf1_cgr").glob("*.json"):
        assert path.read_bytes() == (Path(SPEC) / "SF1_examples" / path.name).read_bytes(), path.name
    assert (FIXTURES / "case_governance_record.schema.json").read_bytes() == (Path(SPEC) / "SF1_examples" / "case_governance_record.schema.json").read_bytes()


def test_action_table_is_the_spec_table_after_the_synthetic_line():
    mine = (FIXTURES / "access_actions.synthetic.csv").read_bytes()
    assert mine == SYNTHETIC_NOTICE.encode() + b"\n" + (Path(SPEC) / "SF2_examples" / "access_actions.synthetic.csv").read_bytes()
