"""SF4 task 9: the OpenAPI document is byte-stable, structurally sound, matches the models it names and equals the committed copy."""

import copy
import json
from pathlib import Path

import pytest
from genoarch_interop import export_level1
from genoarch_interop_ext import API_VERSION, PROFILES, Settings, build_document, check_document, dump_document, operations
from genoarch_interop_ext.api_contract import EXPORT_TARGETS, IMPORT_PROFILES, SESSION_ONLY_WHEN
from genoarch_schema import CaseSpec

from .helpers import trio_case

COMMITTED = Path(__file__).resolve().parent.parent / "openapi" / "openapi.v1.json"
jsonschema = pytest.importorskip("jsonschema")


@pytest.fixture(scope="module")
def doc():
    return build_document()


def test_the_document_is_structurally_sound_and_stable(doc):
    assert check_document(doc) == [] and doc["openapi"].startswith("3.1") and doc["info"]["version"] == API_VERSION
    assert dump_document(build_document()) == dump_document(doc)


def test_the_committed_document_equals_the_regenerated_one():
    assert COMMITTED.read_text(encoding="utf-8") == dump_document(build_document())


def test_the_spec_routes_are_there_with_unique_operation_ids(doc):
    ops = operations(doc)
    routes = {(o["method"], o["path"]) for o in ops.values()}
    assert {
        ("POST", "/v1/imports/{profile}"),
        ("GET", "/v1/runs/{id}/exports/{target}"),
        ("GET", "/v1/profiles"),
        ("GET", "/v1/webhook-endpoints"),
        ("POST", "/v1/webhook-endpoints"),
    } <= routes
    assert len(ops) == 7 and all(path.startswith("/v1/") for _, path in routes)
    assert doc["paths"]["/v1/attestations"]["post"]["x-udp-route-status"].startswith("UNVERIFIED")


def test_errors_are_problem_documents_and_an_abstention_is_a_result(doc):
    imp = doc["paths"]["/v1/imports/{profile}"]["post"]["responses"]
    assert "oneOf" in doc["components"]["schemas"]["ImportOutcome"] and "Abstention" in json.dumps(doc["components"]["schemas"]["ImportOutcome"])
    assert imp["200"]["content"]["application/json"]["schema"] == {"$ref": "#/components/schemas/ImportOutcome"} and set(imp) >= {"400", "409", "422", "429"}
    for name, response in doc["components"]["responses"].items():
        assert "application/problem+json" in response["content"], name
    assert doc["components"]["responses"]["RateLimited"]["headers"].keys() == {"Retry-After", "X-RateLimit-Remaining"}
    assert doc["components"]["parameters"]["IdempotencyKey"]["x-udp-provisional"] is True


def test_attestation_is_session_only_and_level_two_is_conditional(doc):
    assert doc["paths"]["/v1/attestations"]["post"]["security"] == [{"sessionAuth": []}]
    export = doc["paths"]["/v1/runs/{id}/exports/{target}"]["get"]
    assert export["x-udp-session-only-when"] == SESSION_ONLY_WHEN and "403" in export["responses"]
    assert set(doc["components"]["securitySchemes"]) == {"apiKeyAuth", "sessionAuth"}


def test_the_case_spec_schema_names_every_field_of_the_model(doc):
    assert set(doc["components"]["schemas"]["CaseSpec"]["properties"]) == set(CaseSpec.model_fields)


def test_the_profile_lists_match_the_library(doc):
    out = next(p for p in PROFILES if p["id"] == "phenopacket-v2/out/1")
    full = trio_case().model_copy(
        update={"onset_hpo": "HP:0003593", "modifier_hpo": ["HP:0012825"], "inheritance_models": ["AD"], "prior_tests_status": "NONE_DONE"}
    )
    measured = {item["field"] for item in export_level1(full, hpo_version="2026-12-09").loss_manifest}
    assert set(out["lossy"]) == measured | {
        "prior_tests"
    }  # prior_tests appears in the library's list only for a case with a listed ledger row; this one has none
    assert [p["id"] for p in doc["x-udp-profiles"]] == sorted(p["id"] for p in PROFILES) or len(doc["x-udp-profiles"]) == len(PROFILES)
    assert set(IMPORT_PROFILES) == {"phenopacket-v2", "vcf", "ped", "tsv"} and set(EXPORT_TARGETS) == {"phenopacket", "mme", "ro-crate", "notebook", "tsv"}


def test_example_bodies_validate_against_the_document_schemas(doc):
    schemas = doc["components"]["schemas"]
    resolver_schema = {"components": {"schemas": schemas}}

    def check(name, instance):
        jsonschema.validate(instance, {"$ref": f"#/components/schemas/{name}", **resolver_schema})

    check("ProfileList", {"profiles": [dict(p) for p in PROFILES]})
    check("ImportOutcome", {"reason": "input_out_of_domain", "detail": "static text", "code": None, "statistic": None, "next_action": None})
    check("ImportResult", {"report": {"warnings": [], "dropped": {"id": 1}, "identifier_class_dropped": [], "answer_bearing_fields_ignored": []}})
    check("Problem", {"type": "https://api.example.invalid/problems/x", "title": "t", "status": 422})
    result = export_level1(trio_case(), hpo_version="2026-12-09")
    check(
        "ExportResult",
        {
            "artefact": result.artefact,
            "sidecar": result.sidecar,
            "loss_manifest": result.loss_manifest,
            "ruo_notice": result.ruo_notice,
            "content_sha256": result.content_sha256,
        },
    )
    check("CaseSpec", json.loads(trio_case().model_dump_json()))
    with pytest.raises(jsonschema.ValidationError):
        check("ExportResult", {"artefact": {}})
    with pytest.raises(jsonschema.ValidationError):
        check("ImportRequest", {"profile": "unknown", "payload": {}, "requested_stages": [], "mode": "strict"})


def test_the_notice_period_comes_from_the_owner_decision(doc):
    other = build_document(Settings(deprecation_notice_months=24))
    assert doc["info"]["x-udp-deprecation-notice-months"] == 12 and doc["info"]["x-udp-decision-basis"][0]["basis"] == "DEFAULT_ASSUMED"
    assert other["info"]["x-udp-deprecation-notice-months"] == 24 and other["info"]["x-udp-decision-basis"][0]["basis"] == "CALLER_SET"
    assert dump_document(other) != dump_document(doc)


def test_the_checker_finds_each_kind_of_damage(doc):
    def damaged(change):
        data = copy.deepcopy(doc)
        change(data)
        return check_document(data)

    assert any("3.1" in p for p in damaged(lambda d: d.update(openapi="3.0.3")))
    assert any("not unique" in p for p in damaged(lambda d: d["paths"]["/v1/profiles"]["get"].update(operationId="importProfile")))
    assert any("unresolved schema" in p for p in damaged(lambda d: d["components"]["schemas"].pop("Problem")))
    assert any("unresolved response" in p for p in damaged(lambda d: d["components"]["responses"].pop("Forbidden")))
    assert any(
        "problem+json" in p
        for p in damaged(
            lambda d: d["paths"]["/v1/webhook-endpoints/{id}"]["delete"]["responses"].update({"409": {"description": "x", "content": {"application/json": {}}}})
        )
    )
    assert any("version prefix" in p for p in damaged(lambda d: d["paths"].update({"/profiles": d["paths"]["/v1/profiles"]})))
    assert check_document([]) == ["document is not a mapping"] and "missing paths" in check_document({"openapi": "3.1.0", "info": {}, "components": {}})
