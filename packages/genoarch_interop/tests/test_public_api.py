"""The public surface: every exported name exists, the caps equal IMP01's, the lists extend IMP01's, and the files parse as Python 3.10."""

import ast
import re
from pathlib import Path

import genoarch_interop as g
import genoarch_schema.phenopacket as imp01
import pytest
from genoarch_interop import _paths, hgvs_gate, ped, pedigree, phenopacket_in, vcf
from genoarch_schema import CaseSpec

PACKAGE = Path(__file__).resolve().parent.parent


def test_every_exported_name_exists_once():
    assert len(g.__all__) == len(set(g.__all__)) and len(g.__all__) >= 60
    assert [name for name in g.__all__ if not hasattr(g, name)] == []


def test_the_version_matches_the_project_file():
    declared = re.search(r'^version = "([^"]+)"', (PACKAGE / "pyproject.toml").read_text(encoding="utf-8"), re.M).group(1)
    assert g.__version__ == declared == "0.1.0"


def test_the_caps_equal_the_case_spec_limits():
    limits = {
        name: field.metadata[0].max_length for name, field in CaseSpec.model_fields.items() if field.metadata and hasattr(field.metadata[0], "max_length")
    }
    assert phenopacket_in.MAX_VARIANTS == limits["variants"] == 25
    assert pedigree.MAX_PEDIGREE == ped.MAX_PEDIGREE == vcf.MAX_SAMPLES == limits["pedigree"] == 12


def test_the_identifier_and_answer_lists_include_imp01s():
    assert set(imp01._IDENTIFIER_CLASS) <= set(_paths.IDENTIFIER_ROOTS)
    assert set(imp01._ANSWER_BEARING) <= set(_paths.ANSWER_MARKERS)
    assert set(imp01._REWRITTEN) == set(_paths.REWRITTEN_ROOTS)
    assert imp01.MAX_REPORTED_PATHS == _paths.MAX_REPORTED_PATHS and imp01.MAX_DEPTH == _paths.MAX_DEPTH


def test_the_alias_names_point_at_the_converters():
    assert g.convert_to_abstention is not g.convert_from_abstention
    assert callable(g.convert_to_abstention) and callable(g.convert_from_abstention)


def test_the_two_profiles_are_the_ones_sf4_names():
    assert g.PROFILE_OUT == "phenopacket-v2/out/1" and g.PROFILE_IN.startswith("phenopacket-v2/")


def test_the_a10_pattern_is_the_old_one():
    assert hgvs_gate.A10_HGVS_G_PATTERN == r"^(chr)?[\dXYM]+:g\.\d+[ACGT]+>[ACGT]+$"


def test_every_code_table_is_a_mapping_of_e_codes():
    for table in (g.IMPORT_CODES, g.KEY_CODES, g.VCF_CODES, g.PED_CODES, g.ASSEMBLE_CODES):
        assert table and all(isinstance(code, str) and code.isupper() for code in table)


def test_no_refusal_message_holds_a_placeholder_for_input():
    for table in (g.IMPORT_CODES, g.KEY_CODES, g.VCF_CODES, g.PED_CODES, g.ASSEMBLE_CODES):
        for code, message in table.items():
            text = message if isinstance(message, str) else " ".join(str(part) for part in message)
            assert "{" not in text and "%s" not in text, code


@pytest.mark.parametrize("path", sorted(PACKAGE.rglob("*.py")), ids=lambda p: str(p.relative_to(PACKAGE)))
def test_every_python_file_parses_as_python_3_10(path):
    ast.parse(path.read_text(encoding="utf-8"), feature_version=(3, 10))


def test_the_package_declares_python_3_10_and_pydantic_2():
    text = (PACKAGE / "pyproject.toml").read_text(encoding="utf-8")
    assert 'requires-python = ">=3.10"' in text and "pydantic>=2" in text
