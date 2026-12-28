"""Breaking-diff gate for the committed OpenAPI document (SF4 task 9 and section 4.4 stability promises).

`diff_documents(old, new, today=..., changelog=...)` compares two documents and returns findings with a severity: `breaking`, `additive`, `notice` or
`info`. The gate passes (`ok`) when nothing is `breaking`. Rules, from the stability promises: (1) `/v1` is additive, so a removed route, response status,
property or enum value on the request side, a new required parameter or request property, a changed type or a changed security requirement is breaking;
(3) a profile that gains an entry in its `lossy` list without a new version id is breaking; (5) a deprecation needs `deprecated: true`, a changelog entry that
names the operation and an `x-udp-deprecated-since` date, and removal is allowed only after the notice period of D-SF4-6 (12 months by default,
DEFAULT_ASSUMED).
The rule ids are this package's. The comparison is structural over the JSON, with `$ref` compared by name and each component compared on the side
(request or response) that uses it. It is a stand-in for a full OpenAPI differ and does not claim to find every incompatibility.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any, Optional

from .api_contract import operations, resolve_parameters
from .settings import DEFAULT_SETTINGS, Settings

_METHODS = ("get", "post", "put", "patch", "delete")
_REF = re.compile(r"#/components/schemas/([A-Za-z0-9_.-]+)")


@dataclass(frozen=True)
class Finding:
    """One difference: the rule id, the severity, where it is and a static detail."""

    rule: str
    severity: str
    where: str
    detail: str

    def to_dict(self) -> dict[str, str]:
        """JSON-like form."""
        return {"rule": self.rule, "severity": self.severity, "where": self.where, "detail": self.detail}


@dataclass(frozen=True)
class DiffReport:
    """The findings in a fixed order; `ok` is true when none is breaking."""

    findings: tuple[Finding, ...]

    @property
    def ok(self) -> bool:
        """True when no finding is breaking."""
        return all(f.severity != "breaking" for f in self.findings)

    def counts(self) -> dict[str, int]:
        """Findings per severity."""
        out: dict[str, int] = {}
        for finding in self.findings:
            out[finding.severity] = out.get(finding.severity, 0) + 1
        return dict(sorted(out.items()))

    def to_dict(self) -> dict[str, Any]:
        """JSON-like form."""
        return {"ok": self.ok, "counts": self.counts(), "findings": [f.to_dict() for f in self.findings]}


def check_document(doc: Any) -> list[str]:
    """Structural problems of a document (an empty list is a pass): required keys, OpenAPI 3.1, unique operation ids, resolvable refs, problem media type."""
    if not isinstance(doc, Mapping):
        return ["document is not a mapping"]
    problems: list[str] = []
    if not str(doc.get("openapi", "")).startswith("3.1"):
        problems.append("openapi version is not 3.1")
    for key in ("info", "paths", "components"):
        if not isinstance(doc.get(key), Mapping):
            problems.append(f"missing {key}")
    ids: list[str] = []
    names = set((doc.get("components") or {}).get("schemas", {}))
    response_names = set((doc.get("components") or {}).get("responses", {}))
    for path, item in (doc.get("paths") or {}).items():
        if not str(path).startswith("/v"):
            problems.append(f"path {path} has no version prefix")
        for method, op in item.items():
            if method not in _METHODS:
                continue
            ids.append(str(op.get("operationId")))
            for status, response in (op.get("responses") or {}).items():
                if "$ref" in response:
                    if response["$ref"].rsplit("/", 1)[-1] not in response_names:
                        problems.append(f"{method} {path} {status}: unresolved response ref")
                elif "description" not in response:
                    problems.append(f"{method} {path} {status}: no description")
                elif status[:1] in "45" and "content" in response and "application/problem+json" not in response["content"]:
                    problems.append(f"{method} {path} {status}: error without application/problem+json")
    if len(ids) != len(set(ids)) or "None" in ids:
        problems.append("operation ids are missing or not unique")

    def walk(node: Any) -> None:
        if isinstance(node, Mapping):
            ref = node.get("$ref")
            if isinstance(ref, str) and ref.startswith("#/components/schemas/") and ref.rsplit("/", 1)[-1] not in names:
                problems.append("unresolved schema ref")
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(doc)
    return sorted(set(problems))


def _months_between(start: date, end: date) -> int:
    return (end.year - start.year) * 12 + (end.month - start.month) - (1 if end.day < start.day else 0)


def _schema_side(doc: Mapping[str, Any]) -> dict[str, set[str]]:
    """Component schema name to the sides (`request`, `response`) that reach it, following refs."""
    comps = (doc.get("components") or {}).get("schemas", {})
    sides: dict[str, set[str]] = {name: set() for name in comps}

    def visit(node: Any, side: str) -> None:
        if isinstance(node, Mapping):
            ref = node.get("$ref")
            if isinstance(ref, str) and (m := _REF.fullmatch(ref)) and m.group(1) in sides and side not in sides[m.group(1)]:
                sides[m.group(1)].add(side)
                visit(comps[m.group(1)], side)
            for value in node.values():
                visit(value, side)
        elif isinstance(node, list):
            for value in node:
                visit(value, side)

    for item in (doc.get("paths") or {}).values():
        for method, op in item.items():
            if method in _METHODS:
                visit(op.get("requestBody"), "request")
                visit(op.get("parameters"), "request")
                visit(op.get("responses"), "response")
    return sides


def _compare_schema(old: Any, new: Any, where: str, side: str, out: list[Finding], depth: int = 0) -> None:
    if depth > 12 or old == new:
        return
    if not (isinstance(old, Mapping) and isinstance(new, Mapping)):
        out.append(Finding("S01_SCHEMA_CHANGED", "breaking", where, "the schema changed shape"))
        return
    if old.get("$ref") != new.get("$ref"):
        out.append(Finding("S02_REF_CHANGED", "breaking", where, "the referenced schema changed"))
        return
    if old.get("type") != new.get("type") or old.get("const") != new.get("const") or old.get("format") != new.get("format"):
        out.append(Finding("S03_TYPE_CHANGED", "breaking", where, "type, const or format changed"))
    old_enum, new_enum = old.get("enum"), new.get("enum")
    if old_enum != new_enum and old_enum is not None and new_enum is not None:
        removed, added = set(map(str, old_enum)) - set(map(str, new_enum)), set(map(str, new_enum)) - set(map(str, old_enum))
        if removed and side == "request":
            out.append(Finding("S04_ENUM_VALUE_REMOVED", "breaking", where, "a request enum value was removed"))
        if added or (removed and side == "response"):
            out.append(Finding("S05_ENUM_CHANGED", "additive", where, "an enum value was added or a response enum narrowed"))
    elif (old_enum is None) != (new_enum is None):
        out.append(Finding("S03_TYPE_CHANGED", "breaking", where, "an enum was added or removed"))
    old_props, new_props = old.get("properties") or {}, new.get("properties") or {}
    old_req, new_req = set(old.get("required") or []), set(new.get("required") or [])
    for name in sorted(set(old_props) - set(new_props)):
        out.append(Finding("S06_PROPERTY_REMOVED", "breaking", f"{where}.{name}", "a property was removed"))
    for name in sorted(set(new_props) - set(old_props)):
        required_now = name in new_req
        out.append(Finding("S07_PROPERTY_ADDED", "breaking" if required_now and side == "request" else "additive", f"{where}.{name}", "a property was added"))
    if side == "request" and new_req - old_req - (set(new_props) - set(old_props)):
        out.append(Finding("S08_REQUEST_REQUIRED_ADDED", "breaking", where, "a property became required in a request"))
    if side == "response" and old_req - new_req:
        out.append(Finding("S09_RESPONSE_REQUIRED_DROPPED", "breaking", where, "a response property is no longer guaranteed"))
    for name in sorted(set(old_props) & set(new_props)):
        _compare_schema(old_props[name], new_props[name], f"{where}.{name}", side, out, depth + 1)
    for key in ("items",):
        if key in old or key in new:
            _compare_schema(old.get(key), new.get(key), f"{where}[]", side, out, depth + 1)
    for key in ("oneOf", "anyOf", "allOf"):
        if old.get(key) != new.get(key) and (key in old or key in new):
            o, n = old.get(key) or [], new.get(key) or []
            if len(o) != len(n):
                out.append(
                    Finding("S10_COMBINATOR_CHANGED", "breaking" if len(n) < len(o) or side == "request" else "additive", where, f"{key} list length changed")
                )
            else:
                for index, (a, b) in enumerate(zip(o, n)):
                    _compare_schema(a, b, f"{where}.{key}[{index}]", side, out, depth + 1)


def diff_documents(old: Mapping[str, Any], new: Mapping[str, Any], *, today: date, changelog: str = "", settings: Settings = DEFAULT_SETTINGS) -> DiffReport:
    """Compare two documents. `today` is passed in (no clock); `changelog` is the text a deprecation must be named in."""
    out: list[Finding] = []
    old_ops, new_ops = _by_route(old), _by_route(new)
    for route in sorted(old_ops):
        before = old_ops[route]
        if route not in new_ops:
            since = before.get("x-udp-deprecated-since")
            if before.get("deprecated") is True and isinstance(since, str):
                elapsed = _months_between(date.fromisoformat(since), today)
                if elapsed >= settings.deprecation_notice_months:
                    out.append(Finding("R01_REMOVED_AFTER_NOTICE", "info", route, "removed after the notice period"))
                else:
                    out.append(Finding("R01_REMOVED_BEFORE_NOTICE", "breaking", route, "removed before the notice period ended"))
            else:
                out.append(Finding("R01_ROUTE_REMOVED", "breaking", route, "a route was removed without a deprecation"))
            continue
        _compare_operation(before, new_ops[route], route, out, changelog, old, new)
    for route in sorted(set(new_ops) - set(old_ops)):
        out.append(Finding("R02_ROUTE_ADDED", "additive", route, "a route was added"))
    old_sides, new_sides = _schema_side(old), _schema_side(new)
    old_comps, new_comps = (old.get("components") or {}).get("schemas", {}), (new.get("components") or {}).get("schemas", {})
    for name in sorted(old_comps):
        if name not in new_comps:
            if old_sides.get(name):
                out.append(Finding("C01_SCHEMA_REMOVED", "breaking", f"components.schemas.{name}", "a schema in use was removed"))
            continue
        for side in sorted(old_sides.get(name, set()) | new_sides.get(name, set())):
            _compare_schema(old_comps[name], new_comps[name], f"components.schemas.{name}", side, out)
    _compare_profiles(old.get("x-udp-profiles") or [], new.get("x-udp-profiles") or [], out)
    order = {"breaking": 0, "notice": 1, "additive": 2, "info": 3}
    unique = sorted(set(out), key=lambda f: (order[f.severity], f.where, f.rule, f.detail))
    return DiffReport(tuple(unique))


def _by_route(doc: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    return {f"{item['method']} {item['path']}": item["operation"] for item in operations(dict(doc)).values()}


def _compare_operation(
    before: Mapping[str, Any], after: Mapping[str, Any], route: str, out: list[Finding], changelog: str, old_doc: Mapping[str, Any], new_doc: Mapping[str, Any]
) -> None:
    if before.get("operationId") != after.get("operationId"):
        out.append(Finding("O01_OPERATION_ID_CHANGED", "breaking", route, "the operation id changed (generated client names follow it)"))
    if sorted(map(str, before.get("security") or [])) != sorted(map(str, after.get("security") or [])):
        out.append(Finding("O02_SECURITY_CHANGED", "breaking", route, "the security requirement changed"))
    if before.get("x-udp-session-only-when") != after.get("x-udp-session-only-when"):
        out.append(Finding("O03_SESSION_CONDITION_CHANGED", "breaking", route, "the session-only condition changed"))
    old_params = {(p.get("name"), p.get("in")): p for p in resolve_parameters(dict(old_doc), before.get("parameters") or [])}
    new_params = {(p.get("name"), p.get("in")): p for p in resolve_parameters(dict(new_doc), after.get("parameters") or [])}
    for key in sorted(set(old_params) - set(new_params), key=str):
        out.append(Finding("P01_PARAMETER_REMOVED", "breaking", f"{route} {key[1]}:{key[0]}", "a parameter was removed"))
    for key in sorted(set(new_params) - set(old_params), key=str):
        required = bool(new_params[key].get("required"))
        out.append(
            Finding(
                "P02_PARAMETER_ADDED",
                "breaking" if required else "additive",
                f"{route} {key[1]}:{key[0]}",
                "a required parameter was added" if required else "an optional parameter was added",
            )
        )
    for key in sorted(set(old_params) & set(new_params), key=str):
        o, n = old_params[key], new_params[key]
        if not o.get("required") and n.get("required"):
            out.append(Finding("P03_PARAMETER_REQUIRED", "breaking", f"{route} {key[1]}:{key[0]}", "a parameter became required"))
        _compare_schema(o.get("schema"), n.get("schema"), f"{route} {key[1]}:{key[0]}", "request", out)
    old_body, new_body = before.get("requestBody"), after.get("requestBody")
    if old_body is None and new_body is not None and new_body.get("required"):
        out.append(Finding("B01_REQUEST_BODY_REQUIRED", "breaking", route, "a required request body was added"))
    elif old_body is not None and new_body is not None:
        _compare_content(old_body.get("content"), new_body.get("content"), f"{route} body", "request", out)
    old_resp, new_resp = before.get("responses") or {}, after.get("responses") or {}
    for status in sorted(set(old_resp) - set(new_resp)):
        out.append(Finding("RS01_RESPONSE_REMOVED", "breaking", f"{route} {status}", "a response status was removed"))
    for status in sorted(set(new_resp) - set(old_resp)):
        out.append(Finding("RS02_RESPONSE_ADDED", "additive", f"{route} {status}", "a response status was added"))
    for status in sorted(set(old_resp) & set(new_resp)):
        _compare_content((old_resp[status] or {}).get("content"), (new_resp[status] or {}).get("content"), f"{route} {status}", "response", out)
        if (old_resp[status] or {}).get("$ref") != (new_resp[status] or {}).get("$ref"):
            out.append(Finding("RS03_RESPONSE_REF_CHANGED", "breaking", f"{route} {status}", "the response definition changed"))
    if after.get("deprecated") is True and before.get("deprecated") is not True:
        name = str(after.get("operationId"))
        listed = bool(re.search(r"(?<![A-Za-z0-9_])" + re.escape(name) + r"(?![A-Za-z0-9_])", changelog))
        dated = isinstance(after.get("x-udp-deprecated-since"), str)
        out.append(Finding("D01_DEPRECATED", "notice", route, "the operation is now deprecated"))
        if not (listed and dated):
            out.append(Finding("D02_DEPRECATION_INCOMPLETE", "breaking", route, "a deprecation needs a changelog entry naming the operation and a since date"))


def _compare_content(old: Optional[Mapping[str, Any]], new: Optional[Mapping[str, Any]], where: str, side: str, out: list[Finding]) -> None:
    old, new = old or {}, new or {}
    for media in sorted(set(old) - set(new)):
        out.append(Finding("M01_MEDIA_TYPE_REMOVED", "breaking", f"{where} {media}", "a media type was removed"))
    for media in sorted(set(new) - set(old)):
        out.append(Finding("M02_MEDIA_TYPE_ADDED", "additive", f"{where} {media}", "a media type was added"))
    for media in sorted(set(old) & set(new)):
        _compare_schema((old[media] or {}).get("schema"), (new[media] or {}).get("schema"), f"{where} {media}", side, out)


def _compare_profiles(old: list[Mapping[str, Any]], new: list[Mapping[str, Any]], out: list[Finding]) -> None:
    old_by, new_by = {p["id"]: p for p in old}, {p["id"]: p for p in new}
    for pid in sorted(old_by):
        if pid not in new_by:
            out.append(Finding("F01_PROFILE_REMOVED", "breaking", f"profile {pid}", "a profile version was removed"))
            continue
        gained = set(new_by[pid].get("lossy") or []) - set(old_by[pid].get("lossy") or [])
        if gained:
            out.append(Finding("F02_NEW_LOSS_SAME_VERSION", "breaking", f"profile {pid}", "a loss was added without a new profile version"))
        if set(old_by[pid].get("lossy") or []) - set(new_by[pid].get("lossy") or []):
            out.append(Finding("F03_LOSS_REDUCED", "additive", f"profile {pid}", "a loss was removed"))
    for pid in sorted(set(new_by) - set(old_by)):
        out.append(Finding("F04_PROFILE_ADDED", "additive", f"profile {pid}", "a profile version was added"))


__all__ = ["DiffReport", "Finding", "check_document", "diff_documents"]
