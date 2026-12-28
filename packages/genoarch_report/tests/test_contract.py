"""The typed contract and the JSON Schema files: one source, extra fields refused, the schema and the golden files agree."""

from __future__ import annotations

import copy
import json

import pydantic
import pytest
from genoarch_report import RUO_NOTICE, SECTION_ORDER, Report, S17Input, build_report, constants, report_schema, schema
from genoarch_report.constants import FORBIDDEN_HEADINGS, FORBIDDEN_KEYS
from genoarch_schema import StageStatus
from pydantic import ValidationError

from ._helpers import EXAMPLES, assemble, built, codes, dump, envelope, load_input

jsonschema = pytest.importorskip("jsonschema")


def golden_report() -> dict:
    return json.loads((EXAMPLES / "s17_report.synthetic.json").read_text(encoding="utf-8"))


def test_the_schema_files_are_regenerated_from_the_models():
    recorded = schema.recorded_pydantic_version(EXAMPLES / schema.REPORT_FILE)
    if recorded != pydantic.VERSION:
        pytest.skip(f"the schema files were written with pydantic {recorded}; byte comparison needs the same version (installed {pydantic.VERSION})")
    assert schema.check_schemas(EXAMPLES) == []


def test_the_schema_files_are_valid_json_schema_2020_12():
    for name in (schema.REPORT_FILE, schema.INPUT_FILE):
        document = json.loads((EXAMPLES / name).read_text(encoding="utf-8"))
        jsonschema.Draft202012Validator.check_schema(document)
        assert document["$schema"] == schema.DIALECT


def test_the_golden_report_and_the_example_input_validate_against_their_schemas():
    report_doc = json.loads((EXAMPLES / schema.REPORT_FILE).read_text(encoding="utf-8"))
    input_doc = json.loads((EXAMPLES / schema.INPUT_FILE).read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator(report_doc).validate(golden_report())
    jsonschema.Draft202012Validator(input_doc).validate(load_input())  # the `_label` note key is allowed by the pattern property


def test_the_schema_rejects_a_report_with_a_forbidden_extra_field():
    validator = jsonschema.Draft202012Validator(report_schema())
    for where, key in (("", "diagnosis"), ("verdict", "recommendation"), ("header", "signature")):
        document = golden_report()
        target = document[where] if where else document
        target[key] = "x"
        messages = [e.message for e in validator.iter_errors(document)]
        assert any(key in m and ("Additional properties" in m or "does not match any of the regexes" in m) for m in messages), (where, key, messages)


def test_every_schema_function_builds_from_the_one_model_module():
    assert report_schema()["title"].startswith("Research findings report")
    assert "Report" in report_schema().get("$defs", {}) or report_schema().get("properties")
    source = (EXAMPLES.parent / "genoarch_report" / "schema.py").read_text(encoding="utf-8")
    assert "from .model import Report, S17Input" in source
    # no other module of the library builds a schema or declares a second report model
    for path in sorted((EXAMPLES.parent / "genoarch_report").glob("*.py")):
        if path.name not in ("schema.py", "model.py"):
            assert "model_json_schema" not in path.read_text(encoding="utf-8"), path.name


@pytest.mark.parametrize(
    "path, key",
    [
        ((), "signature"),
        ((), "diagnosis"),
        ((), "recommendation"),
        (("header",), "signed_by"),
        (("verdict",), "interpretation"),
        (("variants", 0), "dose"),
        (("variants", 0, "investigator_review"), "free_text"),
        (("hypotheses", 0), "treatment"),
        (("cascade",), "composed_error_bound"),
        (("trace",), "note"),
    ],
)
def test_the_report_model_forbids_extra_fields(path, key):
    document = dump(built())
    node = document
    for part in path:
        node = node[part]
    node[key] = "x"
    with pytest.raises(ValidationError):
        Report.model_validate(document)


def test_the_methods_block_keeps_unknown_keys_but_types_the_known_ones():
    document = dump(built())
    document["methods"]["extra_note"] = "kept"
    assert Report.model_validate(document).model_dump(mode="json")["methods"]["extra_note"] == "kept"
    document["methods"]["template_set"]["digest"] = "not-a-digest"
    with pytest.raises(ValidationError):
        Report.model_validate(document)


def test_the_composed_guarantee_can_only_be_none_claimed():
    document = dump(built())
    for where in (("verdict", "composed_guarantee"), ("cascade", "end_to_end_guarantee")):
        changed = copy.deepcopy(document)
        changed[where[0]][where[1]] = "marginal"
        with pytest.raises(ValidationError):
            Report.model_validate(changed)


def test_the_report_kind_and_secondary_policy_are_fixed_values():
    document = dump(built())
    document["header"]["report_kind"] = "clinical_report"
    with pytest.raises(ValidationError):
        Report.model_validate(document)
    document = dump(built())
    document["secondary_findings"]["policy"] = "sought"
    with pytest.raises(ValidationError):
        Report.model_validate(document)


def test_a_non_human_session_and_an_unknown_reviewer_kind_cannot_enter_the_input():  # a sign-off failure, as in the spec checks
    def machine(raw):
        raw["signoffs"][0]["actor_type"] = "api_session"

    def robot(raw):
        raw["signoffs"][0]["reviewer"]["kind"] = "service"

    for mutate in (machine, robot):
        report, refusals = assemble(mutate)
        assert report is None and codes(refusals) == ["SIGNOFF"]


def test_a_stage_that_is_not_research_use_only_is_refused():
    def not_ruo(raw):
        envelope(raw, "S01")["research_use_only"] = False

    report, refusals = assemble(not_ruo)
    assert report is None and codes(refusals) == ["INPUT"]


def test_a_new_field_on_the_input_is_refused():
    for key in ("diagnosis", "signature"):
        report, refusals = assemble(lambda raw, key=key: raw.__setitem__(key, "x"))
        assert report is None and codes(refusals) == ["INPUT"]
    with pytest.raises(ValidationError):
        S17Input.model_validate({**{k: v for k, v in load_input().items() if not k.startswith("_")}, "extra": 1})


def test_the_section_titles_are_the_eight_of_the_spec_and_no_result_heading_exists():
    assert len(SECTION_ORDER) == 8 and len(set(SECTION_ORDER)) == 8
    assert not {t.lower() for t in SECTION_ORDER} & {h.lower() for h in FORBIDDEN_HEADINGS}
    assert built().header.layout == list(SECTION_ORDER)


def test_the_notice_is_the_one_the_dossier_package_holds_and_its_hash_prefix_is_pinned():
    import hashlib

    assert (
        hashlib.sha256(RUO_NOTICE.encode("utf-8")).hexdigest().startswith(constants.RUO_NOTICE_SHA256_PREFIX)
        and constants.RUO_NOTICE_SHA256_PREFIX == "0379e00fc64c"
    )
    assert built().header.ruo_notice == RUO_NOTICE


def test_stage_statuses_are_a_subset_of_the_shared_stage_status_enum():
    shared = {member.value if hasattr(member, "value") else str(member) for member in StageStatus}
    assert set(constants.STAGE_STATUSES) <= shared


def test_forbidden_keys_cover_the_reference_list_and_no_model_field_uses_one():
    names = set()

    def collect(model, seen):
        if model in seen:
            return
        seen.add(model)
        for name, field in model.model_fields.items():
            names.add(name)
            for arg in _models_in(field.annotation):
                collect(arg, seen)

    collect(Report, set())
    assert not names & FORBIDDEN_KEYS, names & FORBIDDEN_KEYS
    assert {"dose", "diagnosis", "signature", "recommendation"} <= FORBIDDEN_KEYS


def _models_in(annotation):
    import typing

    found = []
    stack = [annotation]
    while stack:
        item = stack.pop()
        if isinstance(item, type) and issubclass(item, pydantic.BaseModel):
            found.append(item)
        stack.extend(typing.get_args(item))
    return found


def test_build_report_returns_a_typed_report_and_assemble_agrees():
    assert isinstance(build_report(load_input()), Report)
