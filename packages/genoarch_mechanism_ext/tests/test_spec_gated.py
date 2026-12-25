"""Checks against the specification files themselves. They run only when GENOARCH_SPEC_DIR names the folder that holds the stage specifications."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from genoarch_mechanism_ext import REGISTRY
from genoarch_mechanism_ext.s06_abstain import S06_CODE_REASONS
from genoarch_mechanism_ext.s07_registry import TOOL_LICENCES

SPEC_DIR = os.environ.get("GENOARCH_SPEC_DIR")
pytestmark = pytest.mark.skipif(not SPEC_DIR, reason="GENOARCH_SPEC_DIR is not set")


def spec(name: str) -> str:
    path = Path(SPEC_DIR or "") / name
    if not path.is_file():
        pytest.skip(f"{name} is not in the folder that GENOARCH_SPEC_DIR names, which is expected to hold the stage specifications.")
    return path.read_text(encoding="utf-8")


@pytest.mark.parametrize("code", sorted(S06_CODE_REASONS))
def test_the_s06_spec_names_each_abstention_code(code):
    assert code in spec("S06 - Mechanism and functional evidence.md")


@pytest.mark.parametrize("token", ["MANE", "SpliceVault", "CellGuide", "Pangolin", "GTEx"])
def test_the_s06_spec_names_the_sources_built_here(token):
    assert token in spec("S06 - Mechanism and functional evidence.md")


@pytest.mark.parametrize("token", ["18.7", "4.3", "S07-ABSTAIN-POWER", "S07-ABSTAIN-SWAP", "S07-BUNDLE-INVALID"])
def test_the_s07_spec_names_the_caps_and_codes(token):
    assert token in spec("S07 - Multi-omics corroboration.md")


@pytest.mark.parametrize("token", ["4646823", "4646827", "recount3", "ChEBI", "Rhea", "HMDB", "Reactome", "PRIDE", "MetaboLights"])
def test_the_s07_spec_names_the_reference_rows(token):
    assert token in spec("S07 - Multi-omics corroboration.md")


@pytest.mark.parametrize("tool", sorted(TOOL_LICENCES))
def test_the_s07_spec_names_each_tool_of_the_licence_table(tool):
    assert tool.lower() in spec("S07 - Multi-omics corroboration.md").lower()


def test_the_registry_has_a_row_for_the_dataset_ids_of_section_3():
    assert {"zenodo_4646823", "zenodo_4646827"} <= set(REGISTRY)
