"""The OpenAPI 3.1 document for the SF4 developer surface (task 9, section 4.4), built from Python data so it is byte-stable and testable.

Why built here and not emitted by the API service: the repository's `api/` folder is a shared file area this package must not edit, and the spec asks for a
committed document that CI compares (`openapi/openapi.v1.json`, written by `genoarch_interop_ext.cli build-openapi`). The routes are the four of SF4 section
4.4 (`POST /v1/imports/{profile}`, `GET /v1/runs/{id}/exports/{target}`, `GET /v1/profiles`, `/v1/webhook-endpoints`) plus one attestation route that the spec
implies and does not name (marked `x-udp-route-status`, UNVERIFIED pick). Rules the document states: errors are `application/problem+json` (RFC 9457); an
abstention is a 200 result and a refused import is 422; idempotency keys follow A10 and, provisionally, the IETF draft (400 missing key, 409 in flight, 422
changed payload); rate-limit headers stay A10's `X-RateLimit-Remaining` and `Retry-After`; attestation and level-2 content sit under a session-only scheme
that an API key cannot satisfy (403). The credential header name `X-Api-Key` and the webhook event names are this package's picks (UNVERIFIED).

OpenAPI 3.1 is used on purpose: SF4 says 3.2.1 is current but the generators read 3.0 and 3.1.
"""

from __future__ import annotations

from typing import Any

from genoarch_schema import CaseSpec

from .api_rules import TTL_SECONDS
from .common import RUO_NOTICE_EXT, dump_json
from .settings import DEFAULT_SETTINGS, Settings

API_VERSION = "1.0.0"
OPENAPI_VERSION = "3.1.0"
IMPORT_PROFILES = ("phenopacket-v2", "vcf", "ped", "tsv")
EXPORT_TARGETS = ("phenopacket", "mme", "ro-crate", "notebook", "tsv")
ATTESTATION_SCOPES = ("level1_terms", "level2_phenotype_variant")  # the two scopes `genoarch_gov` accepts (see genoarch_routing.consent)
WEBHOOK_EVENT_TYPES = ("run.completed", "run.abstained", "run.failed", "export.prepared")  # UNVERIFIED picks
SESSION_ONLY_WHEN = {"level": [2], "target": ["mme"]}  # SF4 section 2: level 2 and mme need S08's attestation
PROBLEM_JSON = "application/problem+json"
JSON = "application/json"

# Profile table (GET /v1/profiles). The lists follow SF4 section 4.2 in its own words; they are a declared loss list, not a conformance claim.
PROFILES: tuple[dict[str, Any], ...] = (
    {
        "id": "phenopacket-v2/in/1",
        "version": "1",
        "standard": "GA4GH Phenopackets v2",
        "direction": "in",
        "lossy": ["answer_bearing_fields", "identifier_fields", "modifiers", "onset", "severity"],
        "refuses": ["cohort", "mixed_builds", "proband_missing_from_pedigree", "term_present_and_excluded", "v1_file"],
    },
    {
        "id": "phenopacket-v2/out/1",
        "version": "1",
        "standard": "GA4GH Phenopackets v2",
        "direction": "out",
        "lossy": ["assembly", "inheritance_models", "modifier_hpo", "onset_hpo", "pedigree", "prior_tests", "prior_tests_status", "variants"],
        "refuses": ["level_2_without_attestation"],
    },
    {
        "id": "vcf/in/1",
        "version": "1",
        "standard": "VCF 4.x and gVCF",
        "direction": "in",
        "lossy": ["header_lines_outside_allow_list", "sample_names"],
        "refuses": ["mixed_builds", "unknown_build"],
    },
    {"id": "ped/in/1", "version": "1", "standard": "PED", "direction": "in", "lossy": ["family_and_individual_ids"], "refuses": ["more_than_12_members"]},
    {
        "id": "mme/out/1",
        "version": "1",
        "standard": "Matchmaker Exchange",
        "direction": "out",
        "lossy": ["disorder_ids_other_than_mim_and_orphanet", "mitochondrial_variants"],
        "refuses": ["no_live_attestation"],
    },
    {
        "id": "ro-crate/out/1",
        "version": "1",
        "standard": "RO-Crate",
        "direction": "out",
        "lossy": ["input_hashes", "case_reference", "governance_id", "restricted_pin_content"],
        "refuses": [],
    },
    {"id": "notebook/out/1", "version": "1", "standard": "Jupyter nbformat", "direction": "out", "lossy": ["genotypes"], "refuses": []},
    {"id": "tsv/out/1", "version": "1", "standard": "tab-separated summary tables", "direction": "out", "lossy": ["genotypes"], "refuses": []},
)


def _ref(name: str) -> dict[str, str]:
    return {"$ref": f"#/components/schemas/{name}"}


def _problem_response(description: str) -> dict[str, Any]:
    return {"description": description, "content": {PROBLEM_JSON: {"schema": _ref("Problem")}}}


def _obj(properties: dict[str, Any], required: list[str] | None = None, *, extra: bool = False) -> dict[str, Any]:
    schema: dict[str, Any] = {"type": "object", "properties": properties, "additionalProperties": extra}
    if required:
        schema["required"] = sorted(required)
    return schema


def _case_spec_schema() -> dict[str, Any]:
    """A compact CaseSpec v2 schema whose property names are the fields of `genoarch_schema.CaseSpec` (a test keeps the two in step)."""
    properties = {name: {} for name in CaseSpec.model_fields}
    properties["schema_version"] = {"const": "2.0"}
    properties["case_id"] = {"type": "string", "pattern": "^case_[0-9a-z]{8,26}$"}
    for name in ("phenotype_terms", "variants", "pedigree", "prior_tests", "requested_stages", "universe", "inheritance_models", "modifier_hpo"):
        properties[name] = {"type": "array"}
    return {
        "type": "object",
        "description": "CaseSpec v2 (SF4 section 4.3, owner decision D-SF4-1 option A); no free text, names or dates finer than a year.",
        "properties": properties,
        "required": ["case_id", "requested_stages", "schema_version"],
        "additionalProperties": False,
    }


def _schemas() -> dict[str, Any]:
    abstention = _obj(
        {
            "reason": {"type": "string"},
            "detail": {"type": "string"},
            "code": {"type": ["string", "null"]},
            "statistic": {"type": ["object", "null"]},
            "next_action": {"type": ["string", "null"]},
        },
        ["reason", "detail"],
    )
    report = _obj(
        {
            "warnings": {"type": "array", "items": _obj({"code": {"type": "string"}, "detail": {"type": "string"}}, ["code", "detail"])},
            "dropped": {"type": "object", "additionalProperties": {"type": "integer", "minimum": 0}},
            "identifier_class_dropped": {"type": "array", "items": {"type": "string"}},
            "answer_bearing_fields_ignored": {"type": "array", "items": {"type": "string"}},
            "hpo_resource_version": {"type": ["string", "null"]},
            "spec_hash": {"type": ["string", "null"], "pattern": "^sha256:[0-9a-f]{64}$"},
            "client_only": _obj({"id_map": {"type": "object", "additionalProperties": {"type": "string"}}}),
        },
        ["warnings", "dropped", "identifier_class_dropped", "answer_bearing_fields_ignored"],
    )
    endpoint = {
        "id": {"type": "string"},
        "url": {"type": "string", "format": "uri"},
        "event_types": {"type": "array", "items": {"enum": list(WEBHOOK_EVENT_TYPES)}},
        "status": {"enum": ["active", "disabled"]},
    }
    return {
        "Abstention": abstention,
        "CaseSpec": _case_spec_schema(),
        "Problem": _obj(
            {
                "type": {"type": "string", "format": "uri-reference"},
                "title": {"type": "string"},
                "status": {"type": "integer"},
                "detail": {"type": "string"},
                "instance": {"type": "string"},
                "abstention": _ref("Abstention"),
            },
            ["type", "title", "status"],
            extra=True,
        ),
        "Profile": _obj(
            {
                "id": {"type": "string"},
                "version": {"type": "string"},
                "standard": {"type": "string"},
                "direction": {"enum": ["in", "out"]},
                "lossy": {"type": "array", "items": {"type": "string"}},
                "refuses": {"type": "array", "items": {"type": "string"}},
            },
            ["id", "version", "standard", "direction", "lossy", "refuses"],
        ),
        "ProfileList": _obj({"profiles": {"type": "array", "items": _ref("Profile")}}, ["profiles"]),
        "ImportRequest": _obj(
            {
                "profile": {"enum": list(IMPORT_PROFILES)},
                "payload": {},
                "requested_stages": {"type": "array", "items": {"type": "string"}},
                "mode": {"enum": ["strict", "report"]},
            },
            ["profile", "payload", "requested_stages", "mode"],
        ),
        "ImportReport": report,
        "ImportResult": _obj({"case_spec": _ref("CaseSpec"), "report": _ref("ImportReport")}, ["report"]),
        "ImportOutcome": {"oneOf": [_ref("ImportResult"), _ref("Abstention")]},
        "ExportResult": _obj(
            {
                "artefact": {"type": "object"},
                "sidecar": {"type": "object"},
                "loss_manifest": {"type": "array", "items": _obj({"field": {"type": "string"}, "reason": {"type": "string"}}, ["field", "reason"], extra=True)},
                "ruo_notice": {"type": "string"},
                "content_sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
            },
            ["artefact", "sidecar", "loss_manifest", "ruo_notice", "content_sha256"],
        ),
        "AttestationRequest": _obj({"scope": {"enum": list(ATTESTATION_SCOPES)}, "expires_at": {"type": "string", "format": "date"}}, ["scope", "expires_at"]),
        "Attestation": _obj(
            {
                "attestation_id": {"type": "string"},
                "scope": {"enum": list(ATTESTATION_SCOPES)},
                "expires_at": {"type": "string", "format": "date"},
                "revoked_at": {"type": ["string", "null"]},
            },
            ["attestation_id", "scope", "expires_at"],
        ),
        "WebhookEndpoint": _obj(endpoint, ["id", "url", "event_types", "status"]),
        "WebhookEndpointCreate": _obj({"url": endpoint["url"], "event_types": endpoint["event_types"]}, ["url", "event_types"]),
        "WebhookEndpointCreated": _obj(
            {**endpoint, "secret": {"type": "string", "description": "shown once, never listed again"}}, ["id", "url", "event_types", "status", "secret"]
        ),
        "WebhookEndpointList": _obj({"endpoints": {"type": "array", "items": _ref("WebhookEndpoint")}}, ["endpoints"]),
    }


def _op(op_id: str, summary: str, security: list[dict[str, list[str]]], responses: dict[str, Any], **extra: Any) -> dict[str, Any]:
    operation: dict[str, Any] = {"operationId": op_id, "summary": summary, "security": security, "responses": responses}
    operation.update(extra)
    return operation


def build_document(settings: Settings = DEFAULT_SETTINGS) -> dict[str, Any]:
    """The OpenAPI document as a plain dict (`dump_document` gives the committed text). `settings` only supplies the D-SF4-6 notice period shown in `info`."""
    any_cred = [{"apiKeyAuth": []}, {"sessionAuth": []}]
    session = [{"sessionAuth": []}]
    ok_err = {"401": {"$ref": "#/components/responses/Unauthorized"}, "429": {"$ref": "#/components/responses/RateLimited"}}
    idem = {"$ref": "#/components/parameters/IdempotencyKey"}
    paths: dict[str, Any] = {
        "/v1/profiles": {
            "get": _op(
                "listProfiles",
                "List import and export profiles with their declared loss lists",
                any_cred,
                {"200": {"description": "profiles", "content": {JSON: {"schema": _ref("ProfileList")}}}, **ok_err},
                tags=["profiles"],
            )
        },
        "/v1/imports/{profile}": {
            "post": _op(
                "importProfile",
                "Validate and convert a file into a CaseSpec v2; the payload is discarded and never logged",
                any_cred,
                {
                    "200": {
                        "description": "an import result or an abstention (an abstention is a result)",
                        "content": {JSON: {"schema": _ref("ImportOutcome")}},
                    },
                    "400": {"$ref": "#/components/responses/MissingIdempotencyKey"},
                    "409": {"$ref": "#/components/responses/IdempotencyInFlight"},
                    "422": {"$ref": "#/components/responses/Refused"},
                    **ok_err,
                },
                tags=["imports"],
                parameters=[{"name": "profile", "in": "path", "required": True, "schema": {"enum": list(IMPORT_PROFILES)}}, idem],
                requestBody={"required": True, "content": {JSON: {"schema": _ref("ImportRequest")}}},
            )
        },
        "/v1/runs/{id}/exports/{target}": {
            "get": _op(
                "getExport",
                "Prepare an export of a run; nothing is sent anywhere",
                any_cred,
                {
                    "200": {"description": "the export", "content": {JSON: {"schema": _ref("ExportResult")}}},
                    "403": {"$ref": "#/components/responses/Forbidden"},
                    "404": _problem_response("no such run"),
                    "422": {"$ref": "#/components/responses/Refused"},
                    **ok_err,
                },
                tags=["exports"],
                **{"x-udp-session-only-when": SESSION_ONLY_WHEN},
                parameters=[
                    {"name": "id", "in": "path", "required": True, "schema": {"type": "string", "pattern": "^[A-Za-z0-9_.:-]{1,64}$"}},
                    {"name": "target", "in": "path", "required": True, "schema": {"enum": list(EXPORT_TARGETS)}},
                    {"name": "level", "in": "query", "required": False, "schema": {"enum": [1, 2], "default": 1}},
                    {"name": "attestation_id", "in": "query", "required": False, "schema": {"type": "string"}},
                ],
            )
        },
        "/v1/attestations": {
            "post": _op(
                "createAttestation",
                "Record a human attestation (session only)",
                session,
                {
                    "201": {"description": "recorded", "content": {JSON: {"schema": _ref("Attestation")}}},
                    "403": {"$ref": "#/components/responses/Forbidden"},
                    "422": {"$ref": "#/components/responses/Refused"},
                    **ok_err,
                },
                tags=["attestations"],
                parameters=[idem],
                requestBody={"required": True, "content": {JSON: {"schema": _ref("AttestationRequest")}}},
                **{"x-udp-route-status": "UNVERIFIED pick: SF4 section 4.4 places attestation under a session-only scheme and names no route"},
            )
        },
        "/v1/webhook-endpoints": {
            "get": _op(
                "listWebhookEndpoints",
                "List webhook endpoints (secrets are never listed)",
                any_cred,
                {"200": {"description": "endpoints", "content": {JSON: {"schema": _ref("WebhookEndpointList")}}}, **ok_err},
                tags=["webhooks"],
            ),
            "post": _op(
                "createWebhookEndpoint",
                "Create a webhook endpoint; the signing secret is returned once",
                any_cred,
                {
                    "201": {"description": "created", "content": {JSON: {"schema": _ref("WebhookEndpointCreated")}}},
                    "400": {"$ref": "#/components/responses/MissingIdempotencyKey"},
                    "409": {"$ref": "#/components/responses/IdempotencyInFlight"},
                    "422": {"$ref": "#/components/responses/Refused"},
                    **ok_err,
                },
                tags=["webhooks"],
                parameters=[idem],
                requestBody={"required": True, "content": {JSON: {"schema": _ref("WebhookEndpointCreate")}}},
            ),
        },
        "/v1/webhook-endpoints/{id}": {
            "delete": _op(
                "deleteWebhookEndpoint",
                "Delete a webhook endpoint",
                any_cred,
                {"204": {"description": "deleted"}, "404": _problem_response("no such endpoint"), **ok_err},
                tags=["webhooks"],
                parameters=[{"name": "id", "in": "path", "required": True, "schema": {"type": "string"}}],
            )
        },
    }
    rate_headers = {
        "Retry-After": {"schema": {"type": "integer", "minimum": 0}, "description": "seconds (RFC 9110 section 10.2.3)"},
        "X-RateLimit-Remaining": {"schema": {"type": "integer", "minimum": 0}},
    }
    return {
        "openapi": OPENAPI_VERSION,
        "info": {
            "title": "Genoarch interoperability surface (draft)",
            "version": API_VERSION,
            "description": RUO_NOTICE_EXT + " Draft of SF4 layer L9. Surfaces built on IETF drafts are marked x-udp-provisional.",
            "x-udp-deprecation-notice-months": settings.deprecation_notice_months,
            "x-udp-decision-basis": settings.label("D-SF4-6"),
        },
        "servers": [{"url": "https://api.example.invalid", "description": "placeholder; no live server exists"}],
        "paths": paths,
        "components": {
            "schemas": _schemas(),
            "parameters": {
                "IdempotencyKey": {
                    "name": "Idempotency-Key",
                    "in": "header",
                    "required": True,
                    "schema": {"type": "string", "minLength": 1, "maxLength": 255},
                    "x-udp-provisional": True,
                    "description": "A10 section 2.4, provisionally the IETF draft: 400 missing, 409 in flight, 422 changed payload; "
                    f"a finished request with the same key and payload is replayed for {TTL_SECONDS // 3600} h ({TTL_SECONDS} s; "
                    "the package's reading of A10 section 5, UNVERIFIED against the draft)",
                }
            },
            "responses": {
                "Unauthorized": _problem_response("no valid credential"),
                "Forbidden": _problem_response("the credential kind may not do this; an API key gets 403 on session-only operations"),
                "MissingIdempotencyKey": _problem_response("the Idempotency-Key header is missing"),
                "IdempotencyInFlight": _problem_response("a request with this key is still running"),
                "Refused": _problem_response("refused or changed payload under a used key; an abstention rides in the problem document"),
                "RateLimited": {**_problem_response("rate limited"), "headers": rate_headers},
            },
            "securitySchemes": {
                "apiKeyAuth": {"type": "apiKey", "in": "header", "name": "X-Api-Key", "description": "header name is an UNVERIFIED pick"},
                "sessionAuth": {"type": "http", "scheme": "bearer", "bearerFormat": "JWT", "description": "A10 section 3: Authorization: Bearer"},
            },
        },
        "x-udp-profiles": [dict(p) for p in PROFILES],
    }


def dump_document(doc: dict[str, Any]) -> str:
    """The committed text of a document: sorted keys, two-space indent, one final newline."""
    return dump_json(doc)


def operations(doc: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """`operationId` to `{method, path, operation}` for every operation of a document."""
    found: dict[str, dict[str, Any]] = {}
    for path, item in doc.get("paths", {}).items():
        for method, operation in item.items():
            if method in ("get", "post", "put", "patch", "delete") and isinstance(operation, dict) and "operationId" in operation:
                found[operation["operationId"]] = {"method": method.upper(), "path": path, "operation": operation}
    return found


def resolve_parameters(doc: dict[str, Any], params: list[Any]) -> list[dict[str, Any]]:
    """The parameters of an operation with each `$ref` into `components.parameters` replaced by the parameter it names."""
    found = (doc.get("components") or {}).get("parameters", {})
    out: list[dict[str, Any]] = []
    for param in params:
        ref = param.get("$ref") if isinstance(param, dict) else None
        out.append(found[ref.rsplit("/", 1)[-1]] if isinstance(ref, str) and ref.rsplit("/", 1)[-1] in found else param)
    return out


__all__ = [
    "API_VERSION",
    "ATTESTATION_SCOPES",
    "EXPORT_TARGETS",
    "IMPORT_PROFILES",
    "OPENAPI_VERSION",
    "PROFILES",
    "SESSION_ONLY_WHEN",
    "WEBHOOK_EVENT_TYPES",
    "build_document",
    "dump_document",
    "operations",
    "resolve_parameters",
]
