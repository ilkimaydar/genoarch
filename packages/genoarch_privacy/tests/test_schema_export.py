"""The exported JSON Schemas: current, valid draft 2020-12, in agreement with the models, and honest about the rules a schema cannot state."""
import json

import jsonschema
import pytest

from genoarch_privacy import assess
from genoarch_privacy.export import DEFAULT_DIR, SCHEMA_MODELS, check_json_schemas, export_json_schemas, json_schema, main, schema_text
from genoarch_privacy.models import REPORT_RULES, REQUEST_RULES, PrivacyReport, PrivacyRequest

from ._helpers import EXAMPLE_NAMES, deep, load_example, request

SCHEMAS = {name: json_schema(name) for name in SCHEMA_MODELS}


def validator(name):
    return jsonschema.Draft202012Validator(SCHEMAS[name])


@pytest.mark.parametrize("name", sorted(SCHEMA_MODELS))
def test_the_schema_is_valid_draft_2020_12(name):
    jsonschema.Draft202012Validator.check_schema(SCHEMAS[name])
    assert SCHEMAS[name]["$schema"] == "https://json-schema.org/draft/2020-12/schema"


@pytest.mark.parametrize("name", sorted(SCHEMA_MODELS))
def test_the_committed_file_is_what_the_models_generate(name):
    assert (DEFAULT_DIR / f"{name}.schema.json").read_text(encoding="utf-8") == schema_text(name)


def test_check_reports_no_stale_file():
    assert check_json_schemas(DEFAULT_DIR) == []


def test_the_text_is_byte_stable():
    assert schema_text("PrivacyReport") == schema_text("PrivacyReport")
    assert schema_text("PrivacyReport").endswith("}\n")


def test_rule_ids_are_listed_with_their_wording():
    assert SCHEMAS["PrivacyRequest"]["x-genoarch-rules"] == REQUEST_RULES
    assert SCHEMAS["PrivacyReport"]["x-genoarch-rules"] == REPORT_RULES
    assert all(len(text) > 20 for text in REQUEST_RULES.values())


def test_the_request_schema_is_closed_at_every_object():
    def walk(node, path="$"):
        if isinstance(node, dict):
            if node.get("type") == "object" and "properties" in node:
                assert node.get("additionalProperties") is False, path
            for key, value in node.items():
                walk(value, f"{path}.{key}")
        elif isinstance(node, list):
            for i, value in enumerate(node):
                walk(value, f"{path}[{i}]")

    for schema in SCHEMAS.values():
        walk(schema)


@pytest.mark.parametrize("name", EXAMPLE_NAMES)
def test_example_requests_and_the_reports_made_from_them_validate(name, corpus, syn_ctx):
    req = load_example(name)["request"]
    validator("PrivacyRequest").validate(req)
    report = assess(req, corpus=corpus, context=syn_ctx).model_dump(mode="json")
    validator("PrivacyReport").validate(report)


def _bad_requests():
    base = request("Seizures began early.")
    cases = {}
    for label, edit in {
        "step": lambda d: d["dest"].update(step="E4"),
        "payload": lambda d: d["dest"].update(payload="images"),
        "case_id": lambda d: d.update(case_id="CASE"),
        "extra": lambda d: d.update(extra=1),
        "tau": lambda d: d["gov"].update(reid_tau=0.03),
        "data_class": lambda d: d["gov"].update(data_class="C9"),
        "text_id": lambda d: d["texts"][0].update(id="bad id"),
        "hash": lambda d: d["gov"].update(governance_hash="zz"),
        "contains": lambda d: d["gov"]["contains"].pop("images"),
        "version": lambda d: d["gov"].update(record_version=0),
    }.items():
        doc = deep(base)
        edit(doc)
        cases[label] = doc
    return cases


@pytest.mark.parametrize("label", sorted(_bad_requests()))
def test_the_schema_and_the_model_both_reject_a_shape_violation(label):
    doc = _bad_requests()[label]
    assert not validator("PrivacyRequest").is_valid(doc)
    with pytest.raises(Exception):  # noqa: B017 - pydantic.ValidationError
        PrivacyRequest.model_validate(doc)


@pytest.mark.parametrize("label", ["pr01", "pr02", "pr03", "pr06"])
def test_rules_that_compare_fields_are_in_the_models_not_in_the_schema(label):
    base = request("x")
    if label == "pr01":
        base["dest"]["step"], base["gov"]["egress_ceiling"] = "E3", "E1"
    elif label == "pr02":
        base["texts"] = [{"id": "a", "text": "x"}, {"id": "a", "text": "y"}]
    elif label == "pr03":
        base["as_of"] = "2026-02-30"
    else:
        base["gov"]["processors_allowed"] = ["svc.one", "svc.one"]
    assert validator("PrivacyRequest").is_valid(base)  # a schema cannot compare fields
    with pytest.raises(Exception):  # noqa: B017
        PrivacyRequest.model_validate(base)


def test_the_report_schema_accepts_what_the_model_accepts_and_names_the_label_values():
    labels = SCHEMAS["PrivacyReport"]["properties"]["label"]
    assert set(labels["enum"]) == {"identifiable", "reduced"}
    assert "de-identified" not in json.dumps(SCHEMAS).lower().replace("never de-identified", "").replace("not de-identified", "")


def test_export_writes_and_check_detects_a_change(tmp_path):
    written = export_json_schemas(tmp_path)
    assert [p.name for p in written] == ["PrivacyReport.schema.json", "PrivacyRequest.schema.json"]
    assert check_json_schemas(tmp_path) == []
    (tmp_path / "PrivacyRequest.schema.json").write_text("{}\n", encoding="utf-8")
    assert check_json_schemas(tmp_path) == ["PrivacyRequest.schema.json"]
    (tmp_path / "PrivacyReport.schema.json").unlink()
    assert check_json_schemas(tmp_path) == ["PrivacyReport.schema.json", "PrivacyRequest.schema.json"]


def test_the_command_line(tmp_path, capsys):
    assert main([str(tmp_path)]) == 0
    assert main(["--check", str(tmp_path)]) == 0
    (tmp_path / "PrivacyReport.schema.json").write_text("{}\n", encoding="utf-8")
    assert main(["--check", str(tmp_path)]) == 1
    assert main(["a", "b"]) == 2
    assert "stale or missing" in capsys.readouterr().err


def test_report_schema_validates_a_report_and_rejects_an_unknown_label(corpus, syn_ctx):
    report = assess(load_example("a_pass_reduced")["request"], corpus=corpus, context=syn_ctx).model_dump(mode="json")
    assert validator("PrivacyReport").is_valid(report)
    report["label"] = "de_identified"
    assert not validator("PrivacyReport").is_valid(report)
    assert PrivacyReport.model_json_schema()["title"] == "PrivacyReport"
