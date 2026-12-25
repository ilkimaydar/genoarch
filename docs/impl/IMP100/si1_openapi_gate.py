"""OpenAPI conventions check and breaking-change gate for the SI1 front-end API (task SI1-T14, component C09). Research use only.

Two things, both offline, both reading only a parsed document (a dict from JSON or YAML):

* check_conventions(doc): the rules the SI1 spec states for the REST API (section API (C09)): problem documents for every error, Idempotency-Key on the four
  creating operations, pagination with limit 1 to 100 and a cursor and no totals, eleven human-only operations that no key can call, versioned paths, reserved
  example hosts.
* diff(old, new) and gate(old, new, changelog): the differences that break a client, and the rule that a break needs a new version prefix and a
  deprecation needs a changelog line.

This is a small stand-in written for the preview work. It is NOT a replacement for a maintained OpenAPI diff tool: it knows the changes listed in BREAKING_RULES
and nothing else, and it has not been checked against the OpenAPI 3.1 text or RFC 9457 beyond what the SI1 spec quotes (UNVERIFIED). Every rule has a negative
test in tests/core/test_si1_openapi_static.py. Command line: python si1_openapi_gate.py check FILE | diff OLD NEW [CHANGELOG]; exit 1 when a rule fails.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

METHODS = ("get", "put", "post", "patch", "delete", "options", "head", "trace")
IDEMPOTENT_OPERATIONS = ("createCase", "createRun", "retryRun", "createReplay")
HUMAN_SCOPE_PREFIXES = ("terms:", "keys:", "account:", "case:purge", "attest", "signoff", "release:", "billing:", "webhooks:")
TOTAL_NAMES = ("total", "count", "total_count", "totalcount")
RESERVED_HOST = re.compile(r"^https?://(?:[a-z0-9-]+\.)*(?:example\.(?:org|com|net)|localhost)(?::\d+)?(?:/|$)")
MAX_DEPTH = 12


def load(path: str | Path) -> dict[str, Any]:
    text = Path(path).read_text(encoding="utf-8")
    if str(path).endswith((".yaml", ".yml")):
        import yaml  # the only place that needs PyYAML; JSON documents need nothing

        return yaml.safe_load(text)
    return json.loads(text)


def pointer(doc: dict, ref: str) -> Any:
    """Follow an internal reference such as #/components/schemas/Problem; raise KeyError when it does not resolve."""
    if not ref.startswith("#/"):
        raise KeyError(ref)
    node: Any = doc
    for part in ref[2:].split("/"):
        part = part.replace("~1", "/").replace("~0", "~")
        if isinstance(node, list):
            node = node[int(part)]
        elif isinstance(node, dict) and part in node:
            node = node[part]
        else:
            raise KeyError(ref)
    return node


def resolve(doc: dict, node: Any) -> Any:
    seen = set()
    while isinstance(node, dict) and "$ref" in node:
        ref = node["$ref"]
        if ref in seen:
            raise KeyError("reference cycle at " + ref)
        seen.add(ref)
        node = pointer(doc, ref)
    return node


def all_refs(node: Any):
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "$ref" and isinstance(v, str):
                yield v
            else:
                yield from all_refs(v)
    elif isinstance(node, list):
        for v in node:
            yield from all_refs(v)


def operations(doc: dict):
    """Yield (path, method, operation, parameters) with the path-level parameters merged in and every reference resolved."""
    for path, item in sorted((doc.get("paths") or {}).items()):
        item = resolve(doc, item)
        shared = [resolve(doc, p) for p in item.get("parameters", [])]
        for m in METHODS:
            if m in item:
                op = item[m]
                own = [resolve(doc, p) for p in op.get("parameters", [])]
                names = {(p["name"], p["in"]) for p in own}
                yield path, m, op, own + [p for p in shared if (p["name"], p["in"]) not in names]


def schema_view(doc: dict, schema: Any, depth: int = 0) -> dict[str, Any]:
    """Properties, required names and type of a schema, with references and allOf merged. Shallow on purpose."""
    out: dict[str, Any] = {"properties": {}, "required": set(), "type": None, "enum": None}
    if depth > MAX_DEPTH:
        return out
    schema = resolve(doc, schema)
    if not isinstance(schema, dict):
        return out
    for part in schema.get("allOf", []):
        sub = schema_view(doc, part, depth + 1)
        out["properties"].update(sub["properties"])
        out["required"] |= sub["required"]
    out["properties"].update(schema.get("properties", {}))
    out["required"] |= set(schema.get("required", []))
    out["type"] = schema.get("type", out["type"])
    out["enum"] = schema.get("enum")
    return out


def json_schema_of(doc: dict, response: Any, media: str = "application/json"):
    response = resolve(doc, response)
    content = (response or {}).get("content", {})
    return content[media].get("schema") if media in content else None


def finding(rule: str, where: str, detail: str) -> dict[str, str]:
    return {"rule": rule, "where": where, "detail": detail}


# ------------------------------------------------------------------------------------------------------------------------------ conventions
def check_conventions(doc: dict) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    if not str(doc.get("openapi", "")).startswith("3.1"):
        out.append(finding("openapi_version", "openapi", "the document must be OpenAPI 3.1"))
    if "research use only" not in str((doc.get("info") or {}).get("description", "")).lower():
        out.append(finding("ruo_statement", "info.description", "the description must carry the research-use-only line"))
    for server in doc.get("servers", []) or []:
        if not RESERVED_HOST.match(str(server.get("url", ""))):
            out.append(finding("reserved_host", "servers", "a server URL is not a reserved example host or localhost"))
    for ref in sorted(set(all_refs(doc))):
        try:
            pointer(doc, ref)
        except (KeyError, ValueError, IndexError):
            out.append(finding("refs_resolve", ref, "the reference does not resolve"))
    ids: dict[str, str] = {}
    for path, method, op, params in operations(doc):
        where = f"{method.upper()} {path}"
        if not re.match(r"^/v[0-9]+/", path):
            out.append(finding("versioned_paths", where, "a path must start with /v and a version number"))
        oid = op.get("operationId")
        if not isinstance(oid, str) or not re.match(r"^[a-z][A-Za-z0-9]*$", oid):
            out.append(finding("operation_ids", where, "operationId must be camelCase words"))
        elif oid in ids:
            out.append(finding("operation_ids", where, f"operationId {oid} is also used by {ids[oid]}"))
        else:
            ids[oid] = where
        responses = op.get("responses") or {}
        for code, resp in responses.items():
            if str(code).startswith(("4", "5")) or code == "default":
                try:
                    content = (resolve(doc, resp) or {}).get("content", {})
                except KeyError:
                    continue  # the unresolved reference is reported above
                if set(content) != {"application/problem+json"}:
                    out.append(finding("problem_errors", f"{where} {code}", "an error response must be application/problem+json only"))
                else:
                    view = schema_view(doc, content["application/problem+json"].get("schema"))
                    if not {"type", "title", "status", "code"} <= view["required"]:
                        out.append(finding("problem_errors", f"{where} {code}", "the problem schema must require type, title, status and code"))
        if oid in IDEMPOTENT_OPERATIONS:
            key = [p for p in params if p.get("name") == "Idempotency-Key" and p.get("in") == "header"]
            if not key or key[0].get("required") is not True:
                out.append(finding("idempotency", where, "Idempotency-Key must be a required header"))
            for code in ("400", "409", "422"):
                if code not in responses:
                    out.append(finding("idempotency", where, f"response {code} (missing key, in flight, changed payload) is not declared"))
        ok = [c for c in responses if str(c).startswith("2")]
        page = None
        for c in ok:
            sch = json_schema_of(doc, responses[c])
            view = schema_view(doc, sch) if sch else None
            if view and "items" in view["properties"]:
                page = view
        by_name = {p["name"]: p for p in params if p.get("in") == "query"}
        if page is not None:
            limit = resolve(doc, by_name.get("limit", {})).get("schema", {}) if "limit" in by_name else {}
            if not (limit.get("type") == "integer" and limit.get("minimum") == 1 and limit.get("maximum") == 100 and limit.get("default") == 25):
                out.append(finding("pagination", where, "limit must be an integer, minimum 1, maximum 100, default 25"))
            if "cursor" not in by_name:
                out.append(finding("pagination", where, "a list needs an opaque cursor parameter"))
            if "next_cursor" not in page["properties"]:
                out.append(finding("pagination", where, "a list response needs next_cursor"))
            if any(n.lower() in TOTAL_NAMES for n in page["properties"]):
                out.append(finding("pagination", where, "a list response must not carry a total"))
        elif "limit" in by_name or "cursor" in by_name:
            out.append(finding("pagination", where, "limit and cursor belong to list operations whose response has items"))
        human = op.get("x-human-only") is True
        sec = op.get("security")
        names = {n for entry in (sec or []) for n in entry}
        scopes = {s for entry in (sec or []) for v in entry.values() for s in v}
        if human:
            if sec is None or names != {"humanSession"}:
                out.append(finding("human_only", where, "a human-only operation must accept the humanSession scheme and nothing else"))
            if "403" not in responses:
                out.append(finding("human_only", where, "a human-only operation must declare 403 (needs_human_session)"))
        elif "humanSession" in names or any(s.startswith(HUMAN_SCOPE_PREFIXES) for s in scopes):
            out.append(finding("human_only", where, "an operation that needs a human session must say x-human-only: true"))
        if op.get("deprecated") is True:
            heads = set()
            for c in ok:
                try:
                    heads |= set((resolve(doc, responses[c]) or {}).get("headers", {}))
                except KeyError:
                    pass
            if not {"Deprecation", "Sunset"} <= heads:
                out.append(finding("deprecation", where, "a deprecated operation must declare the Deprecation and Sunset response headers"))
    return out


# ------------------------------------------------------------------------------------------------------------------------------ breaking changes
BREAKING_RULES = (
    "path_removed", "operation_removed", "operation_id_changed", "required_parameter_added", "parameter_became_required", "parameter_removed",
    "parameter_narrowed", "request_body_became_required", "required_request_property_added", "request_property_type_changed", "success_response_removed",
    "response_property_removed", "response_property_type_changed", "security_tightened", "human_only_added",
)
WARN_RULES = ("response_enum_value_added", "operation_deprecated")


def _keys(doc: dict) -> dict[tuple[str, str], tuple[dict, list]]:
    return {(p, m): (op, params) for p, m, op, params in operations(doc)}


def _schema(p: dict) -> dict:
    return p.get("schema") or {}


def _request_view(doc: dict, op: dict):
    body = resolve(doc, op.get("requestBody") or {})
    sch = ((body or {}).get("content", {}).get("application/json") or {}).get("schema")
    return body, (schema_view(doc, sch) if sch else None)


def diff(old: dict, new: dict) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    before, after = _keys(old), _keys(new)
    for path in sorted(set(old.get("paths", {})) - set(new.get("paths", {}))):
        out.append(finding("path_removed", path, "the path is gone"))
    for key in sorted(set(before) - set(after)):
        if key[0] in new.get("paths", {}):
            out.append(finding("operation_removed", f"{key[1].upper()} {key[0]}", "the operation is gone"))
    for key in sorted(set(before) & set(after)):
        where = f"{key[1].upper()} {key[0]}"
        (o_old, p_old), (o_new, p_new) = before[key], after[key]
        if o_old.get("operationId") != o_new.get("operationId"):
            out.append(finding("operation_id_changed", where, f"{o_old.get('operationId')} became {o_new.get('operationId')}; generated clients change names"))
        old_p = {(p["name"], p["in"]): p for p in p_old}
        new_p = {(p["name"], p["in"]): p for p in p_new}
        for k, p in sorted(new_p.items()):
            if k not in old_p and p.get("required"):
                out.append(finding("required_parameter_added", where, f"parameter {k[0]} is new and required"))
            elif k in old_p:
                if p.get("required") and not old_p[k].get("required"):
                    out.append(finding("parameter_became_required", where, f"parameter {k[0]} is now required"))
                a, b = _schema(old_p[k]), _schema(p)
                if (a.get("type") != b.get("type")) or (b.get("minimum") is not None and (a.get("minimum") is None or b["minimum"] > a["minimum"])) \
                        or (b.get("maximum") is not None and (a.get("maximum") is None or b["maximum"] < a["maximum"])) \
                        or (a.get("enum") and b.get("enum") and not set(a["enum"]) <= set(b["enum"])):
                    out.append(finding("parameter_narrowed", where, f"parameter {k[0]} accepts less than before"))
        for k in sorted(set(old_p) - set(new_p)):
            out.append(finding("parameter_removed", where, f"parameter {k[0]} is gone"))
        b_old, v_old = _request_view(old, o_old)
        b_new, v_new = _request_view(new, o_new)
        if (b_new or {}).get("required") and not (b_old or {}).get("required"):
            out.append(finding("request_body_became_required", where, "the request body is now required"))
        if v_new is not None:
            old_required = v_old["required"] if v_old else set()
            for name in sorted(v_new["required"] - old_required):
                out.append(finding("required_request_property_added", where, f"request property {name} is new and required"))
            for name, spec in v_new["properties"].items():
                if v_old and name in v_old["properties"] and resolve(new, spec).get("type") != resolve(old, v_old["properties"][name]).get("type"):
                    out.append(finding("request_property_type_changed", where, f"request property {name} changed type"))
        r_old, r_new = o_old.get("responses") or {}, o_new.get("responses") or {}
        for code in sorted(set(r_old) - set(r_new)):
            if str(code).startswith("2"):
                out.append(finding("success_response_removed", where, f"response {code} is gone"))
        for code in sorted(set(r_old) & set(r_new)):
            if not str(code).startswith("2"):
                continue
            s_old, s_new = json_schema_of(old, r_old[code]), json_schema_of(new, r_new[code])
            if s_old and s_new:
                w_old, w_new = schema_view(old, s_old), schema_view(new, s_new)
                for name in sorted(set(w_old["properties"]) - set(w_new["properties"])):
                    out.append(finding("response_property_removed", where, f"response property {name} is gone from {code}"))
                for name in sorted(set(w_old["properties"]) & set(w_new["properties"])):
                    a, b = resolve(old, w_old["properties"][name]), resolve(new, w_new["properties"][name])
                    if a.get("type") != b.get("type"):
                        out.append(finding("response_property_type_changed", where, f"response property {name} changed type"))
                    elif a.get("enum") and b.get("enum") and set(b["enum"]) - set(a["enum"]):
                        out.append(finding("response_enum_value_added", where, f"response property {name} can now hold a value that clients may not expect"))
        names_old = {n for e in (o_old.get("security", old.get("security")) or []) for n in e}
        scopes_old = {s for e in (o_old.get("security", old.get("security")) or []) for v in e.values() for s in v}
        scopes_new = {s for e in (o_new.get("security", new.get("security")) or []) for v in e.values() for s in v}
        if scopes_new - scopes_old:
            out.append(finding("security_tightened", where, "a scope is newly required"))
        if o_new.get("x-human-only") is True and o_old.get("x-human-only") is not True:
            used = " (it used " + ", ".join(sorted(names_old)) + ")" if names_old else ""
            out.append(finding("human_only_added", where, "a key that worked now gets 403 needs_human_session" + used))
        if o_new.get("deprecated") is True and o_old.get("deprecated") is not True:
            out.append(finding("operation_deprecated", where, "the operation is newly deprecated"))
    return out


def gate(old: dict, new: dict, changelog: str = "") -> dict[str, Any]:
    """A break in a version that already exists fails (it needs a new prefix); a new deprecation needs a changelog line that names its operationId."""
    found = diff(old, new)
    breaking = [f for f in found if f["rule"] in BREAKING_RULES]
    warnings = [f for f in found if f["rule"] in WARN_RULES]
    missing = []
    for f in warnings:
        if f["rule"] == "operation_deprecated":
            method, path = f["where"].split(" ", 1)
            oid = _keys(new)[(path, method.lower())][0].get("operationId", "")
            if oid not in changelog:
                missing.append(finding("changelog", f["where"], f"the changelog does not name {oid}"))
    return {"ok": not breaking and not missing, "breaking": breaking, "warnings": warnings, "changelog_missing": missing}


def main(argv: list[str]) -> int:
    if len(argv) >= 3 and argv[1] == "check":
        found = check_conventions(load(argv[2]))
        for f in found:
            print(f"{f['rule']}: {f['where']}: {f['detail']}")
        print(f"{len(found)} finding(s)")
        return 1 if found else 0
    if len(argv) >= 4 and argv[1] == "diff":
        log = Path(argv[4]).read_text(encoding="utf-8") if len(argv) > 4 else ""
        result = gate(load(argv[2]), load(argv[3]), log)
        for f in result["breaking"] + result["changelog_missing"] + result["warnings"]:
            print(f"{f['rule']}: {f['where']}: {f['detail']}")
        print("ok" if result["ok"] else "not ok")
        return 0 if result["ok"] else 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
