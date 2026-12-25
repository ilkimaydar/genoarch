"""Task 1: the contract has exactly the spec's classes and fields, validates the spec's fixtures and the spec's JSON Schemas, and refuses what it must."""

import ast
import json

import pytest
from genoarch_structure import contract
from genoarch_structure.contract import ResidueQuery, S10Input, S10Output
from pydantic import BaseModel, ValidationError

from ._helpers import FIXTURES

try:
    import jsonschema
except ImportError:  # the schema check is skipped where jsonschema is not installed
    jsonschema = None


def spec_fields() -> dict[str, set[str]]:
    """Class name to field names, read from the spec's own contract file (copied unchanged into tests/fixtures)."""
    tree = ast.parse((FIXTURES / "s10_contract_spec_copy.txt").read_text(encoding="utf-8"))
    out = {}
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name != "Base":
            out[node.name] = {n.target.id for n in node.body if isinstance(n, ast.AnnAssign)}
    return out


def test_every_spec_class_and_field_is_present_and_nothing_is_added():
    mine = {
        name: set(obj.model_fields)
        for name, obj in vars(contract).items()
        if isinstance(obj, type) and issubclass(obj, BaseModel) and obj.__module__ == contract.__name__ and name != "Base"
    }
    assert mine == spec_fields()


@pytest.mark.parametrize("name", ["example_answered", "example_abstained"])
def test_the_spec_fixtures_validate_and_round_trip(name):
    doc = json.loads((FIXTURES / f"{name}.synthetic.json").read_text(encoding="utf-8"))
    assert doc["synthetic"] is True
    assert S10Input.model_validate(doc["input"]).case_id.startswith("SYN-S10-")
    out = S10Output.model_validate(doc["output"])
    assert S10Output.model_validate(out.model_dump(mode="json")) == out


@pytest.mark.skipif(jsonschema is None, reason="jsonschema is not installed")
@pytest.mark.parametrize("name", ["example_answered", "example_abstained"])
def test_the_spec_fixtures_validate_against_the_spec_json_schemas(name):
    doc = json.loads((FIXTURES / f"{name}.synthetic.json").read_text(encoding="utf-8"))
    for key, schema_file in (("input", "s10_input.schema.json"), ("output", "s10_output.schema.json")):
        schema = json.loads((FIXTURES / schema_file).read_text(encoding="utf-8"))
        jsonschema.validate(doc[key], schema)


@pytest.mark.skipif(jsonschema is None, reason="jsonschema is not installed")
def test_every_example_output_validates_against_the_spec_output_schema():
    from ._helpers import EXAMPLES

    schema = json.loads((FIXTURES / "s10_output.schema.json").read_text(encoding="utf-8"))
    files = sorted((EXAMPLES / "golden").glob("*.golden.json"))
    assert len(files) == 7
    for path in files:
        jsonschema.validate(json.loads(path.read_text(encoding="utf-8"))["output"], schema)


def test_my_schemas_describe_the_same_properties_as_the_spec_schemas():
    spec_in = json.loads((FIXTURES / "s10_input.schema.json").read_text(encoding="utf-8"))
    spec_out = json.loads((FIXTURES / "s10_output.schema.json").read_text(encoding="utf-8"))
    mine = contract.schemas()
    assert set(mine["s10_input"]["properties"]) == set(spec_in["properties"])
    assert set(mine["s10_output"]["properties"]) == set(spec_out["properties"])
    assert set(mine["s10_output"]["$defs"]) == set(spec_out["$defs"])


@pytest.mark.parametrize(
    "bad",
    [
        {"case_id": "c", "knowledge_asof": "2026-06-30", "target": {"uniprot": "P0SYN1"}, "surprise": 1},
        {"case_id": "c", "knowledge_asof": "2026-06-30", "target": {"uniprot": "not-an-accession"}},
        {"case_id": "c", "knowledge_asof": "2026-06-30", "alpha": 1.5, "target": {"uniprot": "P0SYN1"}},
        {"case_id": "c", "knowledge_asof": "2026-02-30", "target": {"uniprot": "P0SYN1"}},
        {"case_id": "c", "knowledge_asof": "2026-06-30", "target": {"uniprot": "P0SYN1"}, "max_prediction_credits": -1},
    ],
)
def test_the_input_refuses_what_the_spec_forbids(bad):
    with pytest.raises(ValidationError):
        S10Input.model_validate(bad)


def test_a_residue_query_needs_a_standard_amino_acid_and_a_positive_position():
    with pytest.raises(ValidationError):
        ResidueQuery(position=0, ref_aa="A")
    with pytest.raises(ValidationError):
        ResidueQuery(position=1, ref_aa="B")
    with pytest.raises(ValidationError):
        ResidueQuery(position=1, ref_aa="A", alt_aa="z")


def test_models_are_immutable():
    q = ResidueQuery(position=1, ref_aa="A")
    with pytest.raises(ValidationError):
        q.position = 2
