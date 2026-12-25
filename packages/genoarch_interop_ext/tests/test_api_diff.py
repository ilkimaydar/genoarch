"""The breaking-diff gate: every rule has a document that triggers it, and a clean diff passes."""

import copy
from datetime import date

import pytest
from genoarch_interop_ext import Settings, build_document, diff_documents

TODAY = date(2026, 12, 25)


@pytest.fixture()
def old():
    return build_document()


def rules(old, change, **kwargs):
    new = copy.deepcopy(old)
    change(new)
    report = diff_documents(old, new, today=kwargs.pop("today", TODAY), **kwargs)
    return report, {f.rule for f in report.findings}


def test_the_same_document_has_no_findings(old):
    report = diff_documents(old, copy.deepcopy(old), today=TODAY)
    assert report.ok and report.findings == () and report.counts() == {}


def test_additive_changes_pass(old):
    def change(d):
        d["paths"]["/v1/extra"] = {"get": {"operationId": "extra", "security": [], "responses": {"200": {"description": "ok"}}}}
        d["components"]["schemas"]["ExportResult"]["properties"]["note"] = {"type": "string"}
        d["paths"]["/v1/runs/{id}/exports/{target}"]["get"]["parameters"].append({"name": "x", "in": "query", "required": False, "schema": {"type": "string"}})
        d["paths"]["/v1/profiles"]["get"]["responses"]["503"] = {"$ref": "#/components/responses/RateLimited"}
        d["x-udp-profiles"].append({"id": "vcf/in/2", "version": "2", "standard": "s", "direction": "in", "lossy": [], "refuses": []})

    report, found = rules(old, change)
    assert report.ok and {"R02_ROUTE_ADDED", "S07_PROPERTY_ADDED", "P02_PARAMETER_ADDED", "RS02_RESPONSE_ADDED", "F04_PROFILE_ADDED"} <= found
    assert all(f.severity == "additive" for f in report.findings)


@pytest.mark.parametrize(
    ("name", "change", "rule"),
    [
        ("route removed", lambda d: d["paths"].pop("/v1/profiles"), "R01_ROUTE_REMOVED"),
        ("response removed", lambda d: d["paths"]["/v1/profiles"]["get"]["responses"].pop("429"), "RS01_RESPONSE_REMOVED"),
        ("response property removed", lambda d: d["components"]["schemas"]["ExportResult"]["properties"].pop("sidecar"), "S06_PROPERTY_REMOVED"),
        (
            "request property made required",
            lambda d: (
                d["components"]["schemas"]["ImportRequest"]["properties"].update(extra={"type": "string"})
                or d["components"]["schemas"]["ImportRequest"]["required"].append("extra")
            ),
            "S07_PROPERTY_ADDED",
        ),
        ("type changed", lambda d: d["components"]["schemas"]["Profile"]["properties"]["version"].update(type="integer"), "S03_TYPE_CHANGED"),
        (
            "request enum value removed",
            lambda d: d["components"]["schemas"]["ImportRequest"]["properties"]["mode"]["enum"].remove("report"),
            "S04_ENUM_VALUE_REMOVED",
        ),
        (
            "response property no longer guaranteed",
            lambda d: d["components"]["schemas"]["ExportResult"]["required"].remove("sidecar"),
            "S09_RESPONSE_REQUIRED_DROPPED",
        ),
        (
            "required parameter added",
            lambda d: d["paths"]["/v1/profiles"]["get"].update(parameters=[{"name": "q", "in": "query", "required": True, "schema": {"type": "string"}}]),
            "P02_PARAMETER_ADDED",
        ),
        ("parameter removed", lambda d: d["paths"]["/v1/runs/{id}/exports/{target}"]["get"]["parameters"].pop(), "P01_PARAMETER_REMOVED"),
        (
            "parameter made required",
            lambda d: d["paths"]["/v1/runs/{id}/exports/{target}"]["get"]["parameters"][2].update(required=True),
            "P03_PARAMETER_REQUIRED",
        ),
        (
            "security widened",
            lambda d: d["paths"]["/v1/attestations"]["post"].update(security=[{"apiKeyAuth": []}, {"sessionAuth": []}]),
            "O02_SECURITY_CHANGED",
        ),
        (
            "session condition dropped",
            lambda d: d["paths"]["/v1/runs/{id}/exports/{target}"]["get"].pop("x-udp-session-only-when"),
            "O03_SESSION_CONDITION_CHANGED",
        ),
        ("operation id renamed", lambda d: d["paths"]["/v1/profiles"]["get"].update(operationId="renamed"), "O01_OPERATION_ID_CHANGED"),
        ("media type removed", lambda d: d["paths"]["/v1/profiles"]["get"]["responses"]["200"]["content"].pop("application/json"), "M01_MEDIA_TYPE_REMOVED"),
        ("new loss in the same profile version", lambda d: d["x-udp-profiles"][0]["lossy"].append("new_loss"), "F02_NEW_LOSS_SAME_VERSION"),
        ("profile removed", lambda d: d["x-udp-profiles"].pop(0), "F01_PROFILE_REMOVED"),
        ("schema removed", lambda d: d["components"]["schemas"].pop("Profile"), "C01_SCHEMA_REMOVED"),
        (
            "request body added as required",
            lambda d: d["paths"]["/v1/profiles"]["get"].update(requestBody={"required": True, "content": {}}),
            "B01_REQUEST_BODY_REQUIRED",
        ),
        ("oneOf narrowed", lambda d: d["components"]["schemas"]["ImportOutcome"]["oneOf"].pop(), "S10_COMBINATOR_CHANGED"),
    ],
)
def test_each_breaking_rule_fails_the_gate(old, name, change, rule):
    report, found = rules(old, change)
    assert not report.ok and rule in found, name


def test_a_loss_removed_from_a_profile_is_additive(old):
    report, found = rules(old, lambda d: d["x-udp-profiles"][0]["lossy"].pop())
    assert report.ok and "F03_LOSS_REDUCED" in found


def deprecated(d, since="2025-12-01"):
    op = d["paths"]["/v1/profiles"]["get"]
    op["deprecated"] = True
    op["x-udp-deprecated-since"] = since


def test_a_deprecation_needs_a_changelog_entry_and_a_date(old):
    report, found = rules(old, deprecated)
    assert not report.ok and found >= {"D01_DEPRECATED", "D02_DEPRECATION_INCOMPLETE"}
    report, found = rules(old, deprecated, changelog="2026-12-25 deprecated listProfiles in favour of a new route")
    assert report.ok and found == {"D01_DEPRECATED"}
    report, found = rules(old, lambda d: (deprecated(d), d["paths"]["/v1/profiles"]["get"].pop("x-udp-deprecated-since")), changelog="listProfiles")
    assert not report.ok and "D02_DEPRECATION_INCOMPLETE" in found
    report, found = rules(old, deprecated, changelog="listProfilesExtra only")
    assert not report.ok


def test_removal_waits_for_the_notice_period_and_the_period_is_the_owner_decision(old):
    deprecated_doc = copy.deepcopy(old)
    deprecated(deprecated_doc, "2026-01-15")
    removed = copy.deepcopy(deprecated_doc)
    removed["paths"].pop("/v1/profiles")
    early = diff_documents(deprecated_doc, removed, today=date(2026, 12, 25))
    late = diff_documents(deprecated_doc, removed, today=date(2027, 1, 15))
    assert not early.ok and {f.rule for f in early.findings} == {"R01_REMOVED_BEFORE_NOTICE"}
    assert late.ok and {f.rule for f in late.findings} == {"R01_REMOVED_AFTER_NOTICE"}
    six_months = diff_documents(deprecated_doc, removed, today=date(2026, 12, 25), settings=Settings(deprecation_notice_months=6))
    assert six_months.ok  # another value of D-SF4-6 changes the verdict
    day_before = diff_documents(deprecated_doc, removed, today=date(2027, 1, 14))
    assert not day_before.ok


def test_the_report_is_ordered_and_serialisable(old):
    report, _ = rules(
        old, lambda d: (d["paths"].pop("/v1/profiles"), d["paths"].update({"/v1/extra": {"get": {"operationId": "extra", "security": [], "responses": {}}}}))
    )
    data = report.to_dict()
    assert data["ok"] is False and data["findings"][0]["severity"] == "breaking" and data["counts"]["additive"] >= 1


def test_an_existing_optional_request_property_that_becomes_required_is_breaking(old):
    before = copy.deepcopy(old)
    before["components"]["schemas"]["ImportRequest"]["properties"]["note_id"] = {"type": "string"}
    after = copy.deepcopy(before)
    after["components"]["schemas"]["ImportRequest"]["required"].append("note_id")
    report = diff_documents(before, after, today=TODAY)
    assert not report.ok and "S08_REQUEST_REQUIRED_ADDED" in {f.rule for f in report.findings}
    loosened = diff_documents(after, before, today=TODAY)
    assert loosened.ok
