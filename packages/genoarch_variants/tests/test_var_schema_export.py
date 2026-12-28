"""S02 T-01: the exported JSON Schema of the S02 report is valid, matches the model, accepts every golden report and refuses a damaged one.

The schema file is a model-derived copy, not the spec's own schema (S02 gives none; UNVERIFIED as what the spec means). Every input is SYNTHETIC.
"""

import copy
import json

import pytest
from genoarch_variants.models import S02Report
from genoarch_variants.schema_export import s02_report_schema, s02_report_schema_text
from pydantic import ValidationError
from var_helpers import GOLDEN, PACKAGE

jsonschema = pytest.importorskip("jsonschema")

SCHEMA_FILE = PACKAGE / "schemas" / "s02_report.schema.json"
REPORTS = ("single_report", "trio_report", "conflict_report")


def committed():
    return json.loads(SCHEMA_FILE.read_text(encoding="utf-8"))


def golden(name):
    return json.loads((GOLDEN / (name + ".json")).read_text(encoding="utf-8"))


def shape(schema):
    """Field names and required names of the top object and of every definition: the part of the schema that does not move with the pydantic version."""
    nodes = {"": schema, **schema.get("$defs", {})}
    return {name: (sorted(node.get("properties", {})), sorted(node.get("required", []))) for name, node in nodes.items()}


def test_the_committed_schema_is_a_valid_json_schema_in_stable_text():
    text = SCHEMA_FILE.read_text(encoding="utf-8")
    jsonschema.Draft202012Validator.check_schema(committed())
    assert text == json.dumps(json.loads(text), indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    assert s02_report_schema_text() == json.dumps(s02_report_schema(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def test_the_committed_schema_names_the_same_fields_as_the_model_does_now():
    assert shape(committed()) == shape(s02_report_schema())
    assert committed()["additionalProperties"] is False and committed()["title"] == "S02Report"


@pytest.mark.parametrize("name", REPORTS)
def test_each_golden_report_is_valid_against_the_committed_schema(name):
    jsonschema.validate(golden(name), committed())
    S02Report.model_validate(golden(name))


def test_a_damaged_report_is_refused_by_the_schema_and_by_the_model_alike():
    good = golden("single_report")
    damaged = []
    unknown = copy.deepcopy(good)
    unknown["invented_field"] = 1
    damaged.append(unknown)
    for field in ("verdict", "build", "counts", "sex"):
        missing = copy.deepcopy(good)
        del missing[field]
        damaged.append(missing)
    wrong = copy.deepcopy(good)
    wrong["counts"]["records"] = "many"
    damaged.append(wrong)
    wrong_top = copy.deepcopy(good)
    wrong_top["verdict"] = ["pass"]
    damaged.append(wrong_top)
    for report in damaged:
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate(report, committed())
        with pytest.raises(ValidationError):
            S02Report.model_validate(report)
