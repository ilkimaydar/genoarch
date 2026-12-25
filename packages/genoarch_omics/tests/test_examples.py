"""The shipped examples: SYNTHETIC headers, the golden outputs, the JSON Schemas and the README walk-through all agree."""

import json
from pathlib import Path

import pytest
from genoarch_omics import S07Output
from genoarch_omics.__main__ import worked_example
from genoarch_omics.export import MODELS, check_schemas, render
from helpers import EXAMPLES, FIXTURES, PACKAGE_DIR, golden_output, read_json

jsonschema = pytest.importorskip("jsonschema")
SCHEMAS = PACKAGE_DIR / "schemas"
INPUTS = {
    "S07_input.synthetic.json": "S07Input",
    "M7D_registry.synthetic.json": "SignatureRegistry",
    "M7D_case.synthetic.json": "Methylation7dCase",
    "L7E_case.synthetic.json": "LongReadCase",
}


def without_header(raw):
    return {key: value for key, value in raw.items() if key not in ("_synthetic", "_label", "synthetic")}


def test_every_json_example_and_fixture_is_labelled_synthetic():
    files = sorted(EXAMPLES.glob("*.json")) + sorted(FIXTURES.glob("*.json"))
    assert len(files) >= 10
    for path in files:
        raw = read_json(path)
        if path.name.endswith(".golden.json"):
            assert path.name == "S07_output.golden.json" and raw["research_use_only"] is True and raw["case_id"].startswith("SYN-")
        label = raw.get("_label", "SYNTHETIC")  # the copy of the S07 spec example carries `_synthetic: true` and no label
        assert (raw.get("_synthetic") is True or raw.get("synthetic") is True) and label.startswith("SYNTHETIC"), path.name
        assert ".synthetic." in path.name or path.name.endswith(".golden.json")


def test_golden_summary_is_what_the_engine_prints():
    text, output = worked_example(EXAMPLES)
    assert (EXAMPLES / "worked_example.golden.txt").read_text(encoding="utf-8") == text
    assert text.startswith("SYNTHETIC worked example, not a real person. Research use only.")
    assert golden_output() == output


def test_committed_schemas_match_the_models():
    assert check_schemas(SCHEMAS) == []
    assert sorted(path.name for path in SCHEMAS.glob("*.json")) == sorted(f"{name}.schema.json" for name in MODELS)
    for name in MODELS:
        assert (SCHEMAS / f"{name}.schema.json").read_text(encoding="utf-8") == render(name)


@pytest.mark.parametrize("filename", sorted(INPUTS))
def test_inputs_validate_against_the_json_schemas_and_extra_fields_fail(filename):
    schema = read_json(SCHEMAS / f"{INPUTS[filename]}.schema.json")
    raw = without_header(read_json(EXAMPLES / filename))
    jsonschema.validate(raw, schema)
    raw["unexpected_field"] = 1
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(raw, schema)  # additionalProperties is false: a bundle with an extra field is refused whole


def test_golden_output_validates_against_the_output_schema():
    schema = read_json(SCHEMAS / "S07Output.schema.json")
    golden = golden_output()
    jsonschema.validate(golden, schema)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(read_json(EXAMPLES / "S07_output.golden.json"), schema)  # the header is for readers; the strict model has no field for it
    assert S07Output.model_validate(golden).to_json_dict() == golden


def test_generated_files_end_with_one_newline_and_all_use_lf():
    for path in [*EXAMPLES.glob("*"), *SCHEMAS.glob("*"), *FIXTURES.glob("*")]:
        assert b"\r" not in path.read_bytes(), path.name
    for path in [
        EXAMPLES / "S07_output.golden.json",
        EXAMPLES / "worked_example.golden.txt",
        *SCHEMAS.glob("*"),
    ]:  # the copies of the SB6 files are kept byte for byte
        data = path.read_bytes()
        assert data.endswith(b"\n") and not data.endswith(b"\n\n"), path.name


def test_the_calibration_example_says_it_is_invented():
    raw = read_json(EXAMPLES / "S07_calibration.synthetic.json")
    assert "SYNTHETIC" in raw["_label"] and "invented" in raw["_label"].lower() and raw["version"] == "syn-cal-0.1"
    assert all(Path(p).name for p in raw["cells"][0]["cell_id"].split("|"))
    assert json.loads(json.dumps(raw)) == raw
