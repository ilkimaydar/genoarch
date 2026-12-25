"""Schema CI and the freeze candidate for the case governance record, schema 1.0 (SF1 backlog task 1).

`check_schema` is the CI half: draft 2020-12, every object closed, no free-text string (every string is an enum, a constant, a pattern or a format, apart
from the `minLength` narrowing inside the `allOf` clauses, which SF1 section 8 allows), 24 clauses covering the 17 invariants INV-01 to INV-17, and the
same invariant ids as the typed model in `genoarch_schema`. `compare_with_model` checks that the JSON Schema of SF1 and the model of IMP01 name the same
top-level fields and the same required fields.

`freeze_manifest` is the freeze half, and only a candidate: it pins the schema digest and the DUO release and lists the NPOA id as UNVERIFIED (it cannot be
confirmed without the live ontology, and no network is used). Freezing is the owner's act under D-SF1-1 to D-SF1-4, all DEFAULT_ASSUMED here, so the manifest
says `frozen: false` and has no field a program could set to freeze it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Iterator, Mapping

import genoarch_gov as gov
from genoarch_gov.duo import PINNED_TABLE_SHA256
from genoarch_schema import INVARIANTS, json_schema
from genoarch_schema.canonical import sha256_hex

from .constants import LABEL_DEFAULT_ASSUMED, LABEL_UNVERIFIED

DRAFT_2020_12 = "https://json-schema.org/draft/2020-12/schema"
EXPECTED_CLAUSES = 24  # SF1 section 2: 17 invariants written as 24 if/then clauses
EXPECTED_INVARIANT_NUMBERS = frozenset("INV-%02d" % n for n in range(1, 18))
NPOA_ID = "DUO:00000044"  # eight digits as SF1 section 3 reports; "confirm before use" (SF1 task 1)
_BOUNDED = ("enum", "const", "pattern", "format")


@dataclass(frozen=True)
class SchemaFinding:
    check: str
    path: str
    message: str


def _walk(node: Any, path: str = "#") -> Iterator[tuple[str, Any]]:
    yield path, node
    if isinstance(node, Mapping):
        for key, value in node.items():
            yield from _walk(value, path + "/" + str(key))
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from _walk(value, "%s/%d" % (path, index))


def _invariant_number(comment: str) -> str:
    match = re.match(r"^(INV-[0-9]{2})", comment)
    return match.group(1) if match else ""


def check_schema(schema: Mapping[str, Any]) -> list[SchemaFinding]:
    """The CI checks. An empty list means every check passed."""
    findings: list[SchemaFinding] = []
    if schema.get("$schema") != DRAFT_2020_12:
        findings.append(SchemaFinding("draft", "#", "the schema does not declare JSON Schema draft 2020-12"))
    for path, node in _walk(schema):
        if not isinstance(node, Mapping):
            continue
        types = node.get("type")
        kinds = types if isinstance(types, list) else [types]
        if "object" in kinds and node.get("additionalProperties") is not False:
            findings.append(SchemaFinding("closed_objects", path, "an object is not closed (additionalProperties is not false)"))
        if "string" in kinds and not any(key in node for key in _BOUNDED) and "/allOf/" not in path:
            findings.append(SchemaFinding("no_free_text", path, "a string is neither an enum, a constant, a pattern nor a format"))
    clauses = schema.get("allOf", [])
    if len(clauses) != EXPECTED_CLAUSES:
        findings.append(SchemaFinding("clauses", "#/allOf", "%d clauses, expected %d" % (len(clauses), EXPECTED_CLAUSES)))
    comments = [clause.get("$comment", "") for clause in clauses]
    numbers = {_invariant_number(c) for c in comments}
    if numbers != EXPECTED_INVARIANT_NUMBERS:
        findings.append(SchemaFinding("invariants", "#/allOf", "the clauses do not cover INV-01 to INV-17 exactly"))
    ids = {c.split(" ", 1)[0] for c in comments if c}
    if ids != set(INVARIANTS):
        findings.append(SchemaFinding("invariants_model", "#/allOf", "the clause ids differ from the invariant ids of the typed model"))
    return findings


def compare_with_model(schema: Mapping[str, Any]) -> list[SchemaFinding]:
    """The SF1 JSON Schema against the JSON Schema generated from the IMP01 model: same property names, same required names."""
    model = json_schema("GovernanceRecord")
    findings = []
    if set(schema.get("properties", {})) != set(model["properties"]):
        findings.append(SchemaFinding("model_properties", "#/properties", "the top-level property names differ from the model"))
    if set(schema.get("required", [])) != set(model.get("required", [])):
        findings.append(SchemaFinding("model_required", "#/required", "the required property names differ from the model"))
    return findings


def schema_digest(schema: Mapping[str, Any]) -> str:
    """SHA-256 of the canonical JSON of the schema: any edit, even of a comment, changes it."""
    return sha256_hex(dict(schema))


def freeze_manifest(schema: Mapping[str, Any]) -> dict[str, Any]:
    """A freeze candidate: digests, counts, the DUO pin and the open items. It never says frozen."""
    findings = check_schema(schema) + compare_with_model(schema)
    decisions = [
        {"decision_id": d.decision_id, "label": LABEL_DEFAULT_ASSUMED, "recommended": d.recommended, "status": d.status}
        for d in (gov.D_SF1_1, gov.D_SF1_2, gov.D_SF1_3, gov.D_SF1_4)
    ]
    return {
        "clauses": len(schema.get("allOf", [])),
        "decisions": decisions,
        "duo_release": gov.PINNED_RELEASE,
        "duo_table_sha256": PINNED_TABLE_SHA256,
        "findings": len(findings),
        "frozen": False,
        "invariants": len(EXPECTED_INVARIANT_NUMBERS),
        "note": "A candidate. The owner freezes the schema under D-SF1-1 to D-SF1-4; this program does not.",
        "npoa": {
            "id": NPOA_ID,
            "in_pinned_table": gov.resolve(NPOA_ID) is not None,
            "status": LABEL_UNVERIFIED,
            "to_do": "confirm the id against the live ontology",
        },
        "schema_digest": schema_digest(schema),
        "schema_id": schema.get("$id"),
        "schema_version": "cgr/1.0",
    }
