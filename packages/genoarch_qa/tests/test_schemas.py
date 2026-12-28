"""JSON Schemas: committed files equal the export, the SL10 examples validate, shape errors are rejected, and what the model accepts the schema accepts."""
from __future__ import annotations

import json

import pytest
from genoarch_qa import export, models

jsonschema = pytest.importorskip("jsonschema")
SCHEMAS = export.build_schemas()


def validator(name):
    return jsonschema.Draft202012Validator(SCHEMAS[name])


def test_all_eight_schemas_exist_and_are_valid_drafts():
    assert sorted(SCHEMAS) == ["criteria_registry", "gate_verdict", "gate_verdict_file", "golden_case", "golden_manifest", "leakage_record",
    "leakage_record_file",
                               "numbers_register"]
    for schema in SCHEMAS.values():
        jsonschema.Draft202012Validator.check_schema(schema)


def test_committed_schemas_equal_the_export():
    assert export.main(["--check"]) == 0
    for name, schema in SCHEMAS.items():
        assert (export.SCHEMA_DIR / f"{name}.schema.json").read_text(encoding="utf-8") == export.render(schema)


def test_schemas_use_wire_names():
    assert "class" in SCHEMAS["gate_verdict"]["$defs"]["GateRow"]["properties"] and "_label" in SCHEMAS["gate_verdict_file"]["properties"]


def test_rule_ids_are_listed_beside_the_schema():
    assert set(SCHEMAS["gate_verdict"]["x-genoarch-rules"]) == set(models.GV_RULES)
    assert set(SCHEMAS["leakage_record"]["x-genoarch-rules"]) == set(models.LK_RULES)
    assert "GC-05" in SCHEMAS["golden_case"]["x-genoarch-rules"] and "GC-10" not in SCHEMAS["golden_case"]["x-genoarch-rules"]


@pytest.mark.parametrize(("name", "schema_name"), [("gate_verdict_synthetic.json", "gate_verdict_file"), ("golden_manifest_synthetic.json", "golden_manifest"),
                                                   ("leakage_record_synthetic.json", "leakage_record_file")])
def test_sl10_examples_validate_against_the_schemas(spec_root, name, schema_name):
    doc = json.loads((spec_root / "SL10_examples" / name).read_text(encoding="utf-8"))
    errors = list(validator(schema_name).iter_errors(doc))
    assert errors == [], [e.message for e in errors[:3]]


def test_generated_documents_validate(tmp_path):
    from . import _helpers as h
    assert not list(validator("gate_verdict").iter_errors(h.verdict([h.row(), h.row("S01-A2", status="NOT_RUN")])))
    assert not list(validator("golden_case").iter_errors(h.case()))
    assert not list(validator("golden_manifest").iter_errors(h.manifest([h.case(), h.t2_case(), h.t3_case()])))
    assert not list(validator("leakage_record").iter_errors(h.record()))


@pytest.mark.parametrize("edit", [
    lambda d: d.update(verdict="MAYBE"), lambda d: d["rows"][0].update(status="GREEN"), lambda d: d["rows"][0].update({"class": "optional"}),
    lambda d: d.update(extra=1), lambda d: d.pop("rows"), lambda d: d["rows"][0].pop("threshold_ref"), lambda d: d.update(target="R3"),
    lambda d: d["rows"][0].update(alpha=2.0), lambda d: d["golden_diff"].update(identical=-1)])
def test_shape_errors_are_rejected_by_the_schema(edit):
    from . import _helpers as h
    doc = h.verdict([h.row()])
    edit(doc)
    assert list(validator("gate_verdict").iter_errors(doc))


@pytest.mark.parametrize("edit", [lambda d: d.update(tier="T4"), lambda d: d.update(use="marketing"), lambda d: d.update(licence_class="E"),
                                  lambda d: d["expected"]["fields"][0].update(rule="approx"), lambda d: d.pop("approved_on"),
                                  lambda d: d.update(approved_by=[])])
def test_golden_case_shape_errors_are_rejected_by_the_schema(edit):
    from . import _helpers as h
    doc = h.case()
    edit(doc)
    assert list(validator("golden_case").iter_errors(doc))


def test_the_model_and_schema_agree_on_a_batch_of_edits():
    """What the model accepts, the schema accepts (the model may be stricter: it also checks the cross-field rules)."""
    from . import _helpers as h
    edits = [("gate_verdict", models.GateVerdict, h.verdict([h.row()]), lambda d: d.update(release_id="R2-x")),
             ("gate_verdict", models.GateVerdict, h.verdict([h.row()]), lambda d: d["rows"][0].update(measured=0.25)),
             ("gate_verdict", models.GateVerdict, h.verdict([h.row()]), lambda d: d["rows"][0].update(note="a note")),
             ("golden_case", models.GoldenCase, h.case(), lambda d: d.update(note="a note")),
             ("golden_case", models.GoldenCase, h.case(), lambda d: d.update(stage_scope=["S01", "S03"])),
             ("leakage_record", models.LeakageRecord, h.record(), lambda d: d["own_source_overlap"].update(note="n"))]
    for name, model, doc, edit in edits:
        edit(doc)
        model.model_validate(doc)
        assert not list(validator(name).iter_errors(doc))
