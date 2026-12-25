"""Static tests of the OpenAPI conventions check and the breaking-change gate (task SI1-T14, component C09; docs/impl/IMP100/si1_openapi_gate.py). Research use only.

The tests read only dicts built here and, when GENOARCH_PLANNING_DIR names the folder that holds stages/, the draft skeleton of the SI1 examples. Nothing is served
and nothing is fetched. Every rule of the conventions check and every rule of the gate has a negative case, and a test counts the rules so a new rule cannot be added
without one. The draft skeleton does NOT pass its own conventions: the findings are pinned below, so a fix of the draft (or a new departure) shows up here.
"""
# ruff: noqa: E501  (fixture dicts and wording lists read better on one line)
from __future__ import annotations

import copy
import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
GATE_PATH = ROOT / "docs" / "impl" / "IMP100" / "si1_openapi_gate.py"
PLANNING_DIR = os.environ.get("GENOARCH_PLANNING_DIR", "")


def _load():
    spec = importlib.util.spec_from_file_location("_imp100_si1_openapi_gate", GATE_PATH)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["_imp100_si1_openapi_gate"] = mod
    spec.loader.exec_module(mod)
    return mod


g = _load()
PROBLEM = {"description": "Problem", "content": {"application/problem+json": {"schema": {"$ref": "#/components/schemas/Problem"}}}}


def mini() -> dict:
    """A small, valid, SYNTHETIC document that follows every convention. Names and hosts are placeholders."""
    return {
        "openapi": "3.1.0",
        "info": {"title": "Synthetic API", "version": "1.0.0", "description": "Research use only. Synthetic."},
        "servers": [{"url": "https://api.example.org"}],
        "security": [{"userToken": []}],
        "paths": {
            "/v1/me": {
                "get": {"operationId": "getMe", "responses": {"200": {"description": "ok", "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Account"}}}}, "401": {"$ref": "#/components/responses/Problem"}}},
                "delete": {"operationId": "deleteMe", "x-human-only": True, "security": [{"humanSession": ["account:delete"]}], "responses": {"200": {"description": "ok"}, "403": {"$ref": "#/components/responses/Problem"}}},
            },
            "/v1/cases": {
                "get": {"operationId": "listCases", "parameters": [{"$ref": "#/components/parameters/Limit"}, {"$ref": "#/components/parameters/Cursor"}],
                        "responses": {"200": {"description": "page", "content": {"application/json": {"schema": {"$ref": "#/components/schemas/CasePage"}}}}}},
                "post": {"operationId": "createCase", "parameters": [{"$ref": "#/components/parameters/IdempotencyKey"}],
                         "requestBody": {"required": True, "content": {"application/json": {"schema": {"$ref": "#/components/schemas/CaseSpec"}}}},
                         "responses": {"201": {"description": "created", "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Case"}}}}, "400": {"$ref": "#/components/responses/Problem"}, "409": {"$ref": "#/components/responses/Problem"}, "422": {"$ref": "#/components/responses/Problem"}}},
            },
        },
        "components": {
            "securitySchemes": {"userToken": {"type": "http", "scheme": "bearer"}, "humanSession": {"type": "oauth2", "flows": {}}},
            "parameters": {
                "Limit": {"name": "limit", "in": "query", "schema": {"type": "integer", "minimum": 1, "maximum": 100, "default": 25}},
                "Cursor": {"name": "cursor", "in": "query", "schema": {"type": "string"}},
                "IdempotencyKey": {"name": "Idempotency-Key", "in": "header", "required": True, "schema": {"type": "string"}},
            },
            "responses": {"Problem": PROBLEM},
            "schemas": {
                "Problem": {"type": "object", "required": ["type", "title", "status", "code"], "properties": {"type": {"type": "string"}, "title": {"type": "string"}, "status": {"type": "integer"}, "code": {"type": "string"}}},
                "Account": {"type": "object", "properties": {"id": {"type": "string"}, "tier": {"type": "string", "enum": ["free", "paid"]}}},
                "CaseSpec": {"type": "object", "required": ["present"], "properties": {"present": {"type": "array"}, "note": {"type": "string"}}},
                "Case": {"type": "object", "properties": {"case_id": {"type": "string"}, "gate": {"type": "string"}}},
                "CasePage": {"type": "object", "properties": {"items": {"type": "array", "items": {"$ref": "#/components/schemas/Case"}}, "next_cursor": {"type": ["string", "null"]}}},
            },
        },
    }


def rules(findings) -> set[str]:
    return {f["rule"] for f in findings}


def test_the_synthetic_document_passes_and_the_checks_only_read_a_dict():
    doc = mini()
    before = json.dumps(doc, sort_keys=True)
    assert g.check_conventions(doc) == []
    assert json.dumps(doc, sort_keys=True) == before
    assert g.diff(doc, copy.deepcopy(doc)) == []
    assert g.gate(doc, copy.deepcopy(doc)) == {"ok": True, "breaking": [], "warnings": [], "changelog_missing": []}


def _op(d, path, method):
    return d["paths"][path][method]


def _components(d, *keys):
    node = d["components"]
    for k in keys[:-1]:
        node = node[k]
    return node, keys[-1]


def _m(f):
    def run(d):
        f(d)
        return d
    return run


def _drop(d, *keys):
    node, last = _components(d, *keys)
    del node[last]


CONVENTION_CASES = {
    "openapi_version": lambda d: d.update(openapi="3.0.3"),
    "ruo_statement": lambda d: d["info"].update(description="A synthetic API."),
    "reserved_host": lambda d: d["servers"].append({"url": "https://api.invalid-example-host.net"}),
    "refs_resolve": lambda d: _op(d, "/v1/me", "get")["responses"].update({"404": {"$ref": "#/components/responses/Missing"}}),
    "versioned_paths": lambda d: d["paths"].update({"/me2": {"get": {"operationId": "getMe2", "responses": {"200": {"description": "ok"}}}}}),
    "operation_ids": lambda d: _op(d, "/v1/me", "delete").update(operationId="getMe"),
    "problem_errors": lambda d: _op(d, "/v1/me", "get")["responses"].update({"401": {"description": "x", "content": {"application/json": {"schema": {"type": "object"}}}}}),
    "idempotency": lambda d: _op(d, "/v1/cases", "post").update(parameters=[]),
    "pagination": lambda d: d["components"]["parameters"]["Limit"]["schema"].update(maximum=1000),
    "human_only": lambda d: _op(d, "/v1/me", "delete").update(security=[{"humanSession": ["account:delete"]}, {"userToken": []}]),
    "deprecation": lambda d: _op(d, "/v1/me", "get").update(deprecated=True),
}


@pytest.mark.parametrize("rule", sorted(CONVENTION_CASES))
def test_every_convention_has_a_negative_case(rule):
    d = mini()
    CONVENTION_CASES[rule](d)
    assert rule in rules(g.check_conventions(d)), rule


def test_the_negative_cases_cover_every_convention_the_module_checks():
    src = GATE_PATH.read_text(encoding="utf-8")
    declared = set(re.findall(r'finding\("([a-z_]+)"', src)) - {"changelog"} - set(g.BREAKING_RULES) - set(g.WARN_RULES)
    assert declared == set(CONVENTION_CASES)


MORE_CONVENTION_CASES = [
    ("idempotency", lambda d: d["components"]["parameters"]["IdempotencyKey"].update(required=False)),
    ("idempotency", lambda d: _op(d, "/v1/cases", "post")["responses"].pop("409")),
    ("idempotency", lambda d: _op(d, "/v1/cases", "post")["responses"].pop("422")),
    ("idempotency", lambda d: _op(d, "/v1/cases", "post")["responses"].pop("400")),
    ("pagination", lambda d: d["components"]["parameters"]["Limit"]["schema"].update(default=50)),
    ("pagination", lambda d: d["components"]["parameters"]["Limit"]["schema"].update(minimum=0)),
    ("pagination", lambda d: _op(d, "/v1/cases", "get").update(parameters=[{"$ref": "#/components/parameters/Limit"}])),
    ("pagination", lambda d: d["components"]["schemas"]["CasePage"]["properties"].pop("next_cursor")),
    ("pagination", lambda d: d["components"]["schemas"]["CasePage"]["properties"].update(total={"type": "integer"})),
    ("pagination", lambda d: _op(d, "/v1/me", "get").update(parameters=[{"$ref": "#/components/parameters/Cursor"}])),
    ("problem_errors", lambda d: d["components"]["schemas"]["Problem"].update(required=["type", "title", "status"])),
    ("problem_errors", lambda d: _op(d, "/v1/me", "get")["responses"].update({"default": {"description": "x", "content": {"application/json": {}}}})),
    ("human_only", lambda d: _op(d, "/v1/me", "delete")["responses"].pop("403")),
    ("human_only", lambda d: _op(d, "/v1/me", "delete").pop("x-human-only")),
    ("human_only", lambda d: _op(d, "/v1/me", "get").update(security=[{"humanSession": ["terms:accept"]}])),
    ("human_only", lambda d: _op(d, "/v1/me", "get").update(security=[{"userToken": ["keys:manage"]}])),
    ("operation_ids", lambda d: _op(d, "/v1/me", "delete").update(operationId="Delete_Me")),
    ("operation_ids", lambda d: _op(d, "/v1/me", "delete").pop("operationId")),
    ("versioned_paths", lambda d: d["paths"].update({"/v/x": {"get": {"operationId": "getX", "responses": {"200": {"description": "ok"}}}}})),
    ("reserved_host", lambda d: d["servers"].append({"url": "ftp://files.example.org/v1"})),
    ("refs_resolve", lambda d: d["components"]["schemas"]["Case"]["properties"].update(x={"$ref": "#/components/schemas/Nope"})),
]


@pytest.mark.parametrize(("rule", "mutate"), MORE_CONVENTION_CASES, ids=[f"{r}-{i}" for i, (r, _) in enumerate(MORE_CONVENTION_CASES)])
def test_each_convention_fires_for_each_way_of_breaking_it(rule, mutate):
    d = mini()
    mutate(d)
    assert rule in rules(g.check_conventions(d))


def test_a_deprecated_operation_with_both_headers_passes_and_with_one_header_does_not():
    d = mini()
    op = _op(d, "/v1/me", "get")
    op["deprecated"] = True
    op["responses"]["200"]["headers"] = {"Deprecation": {"schema": {"type": "string"}}, "Sunset": {"schema": {"type": "string"}}}
    assert g.check_conventions(d) == []
    del op["responses"]["200"]["headers"]["Sunset"]
    assert rules(g.check_conventions(d)) == {"deprecation"}


def test_a_reference_cycle_is_reported_not_followed_forever():
    d = mini()
    d["components"]["schemas"]["A"] = {"$ref": "#/components/schemas/B"}
    d["components"]["schemas"]["B"] = {"$ref": "#/components/schemas/A"}
    with pytest.raises(KeyError):
        g.resolve(d, {"$ref": "#/components/schemas/A"})


# ------------------------------------------------------------------------------------------------------------------------------ the gate
def _case(*mutations):
    d = mini()
    for m in mutations:
        m(d)
    return d


BREAKS = {
    "path_removed": lambda n: n["paths"].pop("/v1/cases"),
    "operation_removed": lambda n: n["paths"]["/v1/cases"].pop("post"),
    "operation_id_changed": lambda n: _op(n, "/v1/cases", "get").update(operationId="listAllCases"),
    "required_parameter_added": lambda n: _op(n, "/v1/me", "get").update(parameters=[{"name": "region", "in": "query", "required": True, "schema": {"type": "string"}}]),
    "parameter_became_required": lambda n: n["components"]["parameters"]["Cursor"].update(required=True),
    "parameter_removed": lambda n: _op(n, "/v1/cases", "get").update(parameters=[{"$ref": "#/components/parameters/Limit"}]),
    "parameter_narrowed": lambda n: n["components"]["parameters"]["Limit"]["schema"].update(maximum=50),
    "request_body_became_required": lambda n: _op(n, "/v1/me", "delete").update(requestBody={"required": True, "content": {"application/json": {"schema": {"type": "object"}}}}),
    "required_request_property_added": lambda n: n["components"]["schemas"]["CaseSpec"].update(required=["present", "note"]),
    "request_property_type_changed": lambda n: n["components"]["schemas"]["CaseSpec"]["properties"].update(present={"type": "string"}),
    "success_response_removed": lambda n: _op(n, "/v1/cases", "post")["responses"].pop("201"),
    "response_property_removed": lambda n: n["components"]["schemas"]["Case"]["properties"].pop("gate"),
    "response_property_type_changed": lambda n: n["components"]["schemas"]["Case"]["properties"].update(gate={"type": "integer"}),
    "security_tightened": lambda n: _op(n, "/v1/cases", "get").update(security=[{"userToken": ["cases:read"]}]),
    "human_only_added": lambda n: _op(n, "/v1/cases", "post").update({"x-human-only": True}),
}


def _old_for(rule):
    d = mini()
    if rule == "request_body_became_required":
        _op(d, "/v1/me", "delete")["requestBody"] = {"required": False, "content": {"application/json": {"schema": {"type": "object"}}}}
    if rule == "parameter_became_required":
        pass
    return d


@pytest.mark.parametrize("rule", sorted(BREAKS))
def test_every_breaking_change_is_caught_and_stops_the_gate(rule):
    old, new = _old_for(rule), _old_for(rule)
    BREAKS[rule](new)
    assert rule in rules(g.diff(old, new)), rule
    result = g.gate(old, new)
    assert result["ok"] is False and rule in rules(result["breaking"])


def _with_sort(values):
    d = mini()
    _op(d, "/v1/me", "get")["parameters"] = [{"name": "sort", "in": "query", "schema": {"type": "string", "enum": values, "minimum": 1}}]
    return d


NARROWINGS = {
    "type changed": lambda n: n["components"]["parameters"]["Cursor"]["schema"].update(type="integer"),
    "minimum raised": lambda n: n["components"]["parameters"]["Limit"]["schema"].update(minimum=5),
    "maximum lowered": lambda n: n["components"]["parameters"]["Limit"]["schema"].update(maximum=50),
    "maximum added where there was none": lambda n: _op(n, "/v1/me", "get")["parameters"][0]["schema"].update(maximum=3),
}


@pytest.mark.parametrize("name", sorted(NARROWINGS))
def test_a_parameter_that_accepts_less_than_before_is_a_break(name):
    old, new = _with_sort(["a", "b"]), _with_sort(["a", "b"])
    NARROWINGS[name](new)
    assert "parameter_narrowed" in rules(g.diff(old, new)), name


def test_a_parameter_enum_that_loses_a_value_is_a_break_and_one_that_gains_a_value_is_not():
    assert "parameter_narrowed" in rules(g.diff(_with_sort(["a", "b"]), _with_sort(["a"])))
    assert g.diff(_with_sort(["a"]), _with_sort(["a", "b"])) == []
    assert g.diff(_with_sort(["a", "b"]), _with_sort(["b", "a"])) == []


def test_the_breaking_cases_are_exactly_the_rules_the_gate_lists():
    assert set(BREAKS) == set(g.BREAKING_RULES)


ADDITIVE = {
    "a new path": lambda n: n["paths"].update({"/v1/terms": {"get": {"operationId": "listTerms", "responses": {"200": {"description": "ok"}}}}}),
    "a new operation": lambda n: n["paths"]["/v1/cases"].update({"put": {"operationId": "replaceCases", "responses": {"200": {"description": "ok"}}}}),
    "a new optional query parameter": lambda n: _op(n, "/v1/me", "get").update(parameters=[{"name": "verbose", "in": "query", "schema": {"type": "boolean"}}]),
    "a new response property": lambda n: n["components"]["schemas"]["Case"]["properties"].update(label={"type": "string"}),
    "a new optional request property": lambda n: n["components"]["schemas"]["CaseSpec"]["properties"].update(extra={"type": "string"}),
    "a new error response": lambda n: _op(n, "/v1/me", "get")["responses"].update({"404": {"$ref": "#/components/responses/Problem"}}),
    "a looser limit": lambda n: n["components"]["parameters"]["Limit"]["schema"].update(maximum=200),
    "a looser request type list": lambda n: n["components"]["schemas"]["CaseSpec"].update(required=[]),
}


@pytest.mark.parametrize("name", sorted(ADDITIVE))
def test_additive_changes_pass_the_gate(name):
    old, new = mini(), mini()
    ADDITIVE[name](new)
    assert g.diff(old, new) == [], name
    assert g.gate(old, new)["ok"] is True


def test_a_new_value_in_a_response_enum_is_a_warning_not_a_break():
    old, new = mini(), mini()
    new["components"]["schemas"]["Account"]["properties"]["tier"]["enum"].append("team")
    out = g.gate(old, new)
    assert out["ok"] is True and rules(out["warnings"]) == {"response_enum_value_added"}


def test_a_new_deprecation_needs_a_changelog_line_that_names_the_operation():
    old, new = mini(), mini()
    op = _op(new, "/v1/me", "get")
    op["deprecated"] = True
    op["responses"]["200"]["headers"] = {"Deprecation": {"schema": {"type": "string"}}, "Sunset": {"schema": {"type": "string"}}}
    assert g.gate(old, new)["ok"] is False and rules(g.gate(old, new)["changelog_missing"]) == {"changelog"}
    assert g.gate(old, new, "getMe is deprecated, see Sunset.")["ok"] is True
    assert g.gate(old, new, "getMeNot is deprecated")["ok"] is True  # a substring match is all this stand-in checks: UNVERIFIED as a rule, named in the report
    assert g.gate(old, new, "something else")["ok"] is False


def test_a_break_inside_a_new_version_prefix_does_not_touch_the_old_one():
    old, new = mini(), mini()
    new["paths"]["/v2/cases"] = copy.deepcopy(new["paths"]["/v1/cases"])
    new["paths"]["/v2/cases"]["get"]["operationId"] = "listCasesV2"
    new["paths"]["/v2/cases"]["post"]["operationId"] = "createCaseV2"
    assert g.diff(old, new) == []
    assert g.check_conventions(new) == []


def test_the_command_line_exits_one_on_a_finding_and_zero_on_a_clean_document(tmp_path):
    good, bad, old = tmp_path / "good.json", tmp_path / "bad.json", tmp_path / "old.json"
    good.write_text(json.dumps(mini()), encoding="utf-8")
    old.write_text(json.dumps(mini()), encoding="utf-8")
    broken = mini()
    broken["paths"].pop("/v1/cases")
    bad.write_text(json.dumps(broken), encoding="utf-8")

    def run(*args):
        return subprocess.run([sys.executable, "-I", str(GATE_PATH), *args], capture_output=True, text=True, check=False)

    assert run("check", str(good)).returncode == 0
    assert run("diff", str(old), str(good)).returncode == 0
    r = run("diff", str(old), str(bad))
    assert r.returncode == 1 and "path_removed" in r.stdout
    assert run().returncode == 2


def test_the_module_reads_files_and_nothing_else():
    src = GATE_PATH.read_text(encoding="utf-8")
    for token in ("urllib", "socket", "requests", "http.client", "subprocess", "os.system", "eval(", "exec(", "open(", "environ"):
        assert token not in src, token
    assert "import yaml" in src and src.index("import yaml") > src.index("def load")  # PyYAML is imported only where a YAML file is read


# ------------------------------------------------------------------------------------------------------------------------------ the draft skeleton
SKELETON = Path(PLANNING_DIR) / "stages" / "SI1_examples" / "openapi_skeleton.yaml" if PLANNING_DIR else None
PINNED_FINDINGS = [
    ("human_only", "DELETE /v1/keys/{key_id}"), ("human_only", "GET /v1/keys"),
    ("idempotency", "POST /v1/runs/{run_id}/replays"), ("idempotency", "POST /v1/runs/{run_id}/retry"),
    ("pagination", "GET /v1/keys"), ("pagination", "GET /v1/profiles"), ("pagination", "GET /v1/runs/{run_id}/diff"), ("pagination", "GET /v1/terms"), ("pagination", "GET /v1/webhook-endpoints"),
]


@pytest.fixture(scope="module")
def skeleton():
    if SKELETON is None or not SKELETON.exists():
        pytest.skip("set GENOARCH_PLANNING_DIR to the folder that holds stages/ to check the draft skeleton")
    pytest.importorskip("yaml")
    return g.load(SKELETON)


def test_the_draft_skeleton_has_the_counts_the_spec_states(skeleton):
    ops = list(g.operations(skeleton))
    assert (len(skeleton["paths"]), len(ops), len(set(g.all_refs(skeleton)))) == (35, 42, 55)
    human = "acceptTerms attestGovernance confirmRelease createWebhookEndpoint deleteMe exportMyData purgeCase signOffReview".split()
    human += "createKey listKeys revokeKey".split()  # the three that manage access keys
    assert sorted(op["operationId"] for _, _, op, _ in ops if op.get("x-human-only")) == sorted(human)
    assert [op["operationId"] for _, _, op, _ in ops if op["operationId"] in g.IDEMPOTENT_OPERATIONS] != []


def test_the_draft_skeleton_departs_from_its_own_conventions_in_exactly_these_places(skeleton):
    found = g.check_conventions(skeleton)
    assert sorted({(f["rule"], f["where"]) for f in found}) == PINNED_FINDINGS
    assert len(found) == 21


def test_the_gate_passes_the_draft_against_itself_and_stops_a_removed_operation(skeleton):
    assert g.gate(skeleton, copy.deepcopy(skeleton))["ok"] is True
    cut = copy.deepcopy(skeleton)
    del cut["paths"]["/v1/me"]["delete"]
    assert g.gate(skeleton, cut)["ok"] is False
