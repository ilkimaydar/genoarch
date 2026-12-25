"""SB9-01, the part that needs the S09 contract decision: the S09 schema edits and the A10 catalogue of the 24 texts.

IMP39 built the four blocks, the closed lists, the models and the texts but made no schema edit. This module derives EXTENDED COPIES of the S09 input and
output schemas (the originals are never touched; a caller passes the schema as a dict) and builds the catalogue of texts. The edits are the resolution
that the SB9 conflicts table proposes for its first row (decision label `S09-contract`, DEFAULT_ASSUMED, `adopt`):

* input: `params.oligo_mode`, `targets[].cds_length_nt`, `targets[].variants[].exon_context` (the names are UNVERIFIED in SB9 section 2);
* output: the four optional blocks with closed enums, the two validity codes (plus `S09D-NOT_REPLAYABLE`, read as an abstention code as in IMP39),
  a closed `resolves_with.action` list, and the rule that an abstention carries no `reach_map` and no `oligo_criteria` (invariant I6, RT-07).

With `s09_contract="keep"` the copies equal the originals. The tokens of the closed action list follow the pattern that the shared abstention record
uses (theme TH12 of the interface decisions: lower case, letters, digits and underscores).
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
import string
from typing import Any, Mapping

from genoarch_target import vocab

from .settings import DEFAULT_SETTINGS, DecisionSettings, assumptions

ACTION_PATTERN = re.compile(r"^[a-z][a-z0-9_]{1,47}$")  # TH12: the token pattern of the shared resolves_with record
PREFIXES = ("S09A", "S09B", "S09C", "S09D")  # SB9 section 5: the flag-code prefixes
EXPECTED_COUNTS = {"texts": 24, "flag_codes": 20, "abstention_codes": 2, "notes": 2}  # SB9 section 5

_STATE_VALUES = sorted(set(vocab.SCORE_STATE.values()) | set(vocab.STATE_EXTRA))
_SENS = {
    "type": "object",
    "required": ["score", "state", "date", "pin"],
    "properties": {
        "score": {"enum": [3, 2, 1, 0, 30, 40, -1, None]},
        "state": {"enum": _STATE_VALUES},
        "date": {"type": ["string", "null"]},
        "pin": {"type": ["string", "null"]},
    },
}
_FLAGS = {"type": "array", "items": {"type": "string", "enum": list(vocab.FLAG_CODES)}}


def block_schemas() -> dict[str, dict[str, Any]]:
    """JSON-Schema fragments of the four optional output blocks (SB9 section 2); every closed list is taken from `genoarch_target.vocab`."""
    return {
        "mechanism_map": {
            "type": "object",
            "required": ["labels", "sensitivity", "warnings", "flags"],
            "properties": {
                "labels": {"type": "array"},
                "sensitivity": {"type": "object", "required": ["hi", "ts", "constraint", "mave"], "properties": {"hi": _SENS, "ts": _SENS}},
                "warnings": {"type": "array", "items": {"type": "object", "required": ["code", "applies_to", "text_id"]}},
                "flags": _FLAGS,
            },
        },
        "reach_map": {
            "type": "object",
            "required": ["rule_table", "inputs", "cells", "flags"],
            "properties": {
                "rule_table": {"type": "object", "properties": {"state": {"enum": ["draft", "signed"]}}},
                "cells": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "required": ["modality", "tissue", "family", "verdict", "conditions", "flags"],
                        "properties": {
                            "family": {"enum": list(vocab.REACH_FAMILIES)},
                            "verdict": {"enum": list(vocab.REACH_VERDICTS)},
                            "conditions": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "required": ["id", "state", "strength"],
                                    "properties": {"state": {"enum": list(vocab.CONDITION_STATES)}, "strength": {"enum": ["curated", "assumed", None]}},
                                },
                            },
                        },
                    },
                },
                "flags": _FLAGS,
            },
        },
        "oligo_criteria": {
            "type": "object",
            "required": ["mode", "state", "criteria_source", "approaches", "note_id", "flags"],
            "properties": {
                "mode": {"enum": list(vocab.OLIGO_MODES)},
                "state": {"enum": list(vocab.OLIGO_STATES)},
                "approaches": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "required": ["approach", "category", "functional_evidence", "criteria"],
                        "properties": {
                            "approach": {"enum": list(vocab.APPROACHES)},
                            "category": {"enum": list(vocab.CRITERIA_CATEGORIES)},
                            "functional_evidence": {"enum": list(vocab.FUNCTIONAL_EVIDENCE)},
                            "basis": {"enum": [*vocab.BASES, None]},
                        },
                    },
                },
                "note_id": {"enum": list(vocab.FIXED_NOTES)},
                "flags": _FLAGS,
            },
        },
        "validity_gate": {
            "type": "object",
            "required": ["source", "pin", "gate", "pairs", "ot_check", "flags"],
            "properties": {
                "source": {"const": "4c"},
                "gate": {"enum": list(vocab.GATES)},
                "pairs": {"type": "array", "items": {"type": "object", "properties": {"state": {"enum": list(vocab.GATE)}}}},
                "flags": _FLAGS,
            },
        },
    }


def closed_actions() -> list[str]:
    """The closed `resolves_with.action` list: the tokens of `genoarch_target.vocab.RESOLVE_ACTIONS` (four S09 picks of IMP39 and the five SB9 actions)."""
    return list(vocab.RESOLVE_ACTIONS)


def extend_input_schema(base: Mapping[str, Any], settings: DecisionSettings = DEFAULT_SETTINGS) -> dict[str, Any]:
    """A copy of the S09 input schema with the three optional SB9 keys (unchanged copy under `s09_contract="keep"`)."""
    schema = copy.deepcopy(dict(base))
    if settings.s09_contract != "adopt":
        return schema
    schema["properties"]["params"]["properties"]["oligo_mode"] = {
        "enum": list(vocab.OLIGO_MODES),
        "default": "class",
        "description": "SB9 section 2; name UNVERIFIED.",
    }
    target = schema["$defs"]["target"]["properties"]
    target["cds_length_nt"] = {"type": "integer", "minimum": 1, "description": "SB9 section 2; name UNVERIFIED. Coding length, nucleotides."}
    target["variants"]["items"]["properties"]["exon_context"] = {
        "type": "object",
        "additionalProperties": False,
        "required": ["exon_index", "exon_count", "frame_preserved_if_skipped"],
        "properties": {
            "exon_index": {"type": "integer", "minimum": 1},
            "exon_count": {"type": "integer", "minimum": 1},
            "frame_preserved_if_skipped": {"type": ["boolean", "null"]},
        },
        "description": "SB9 section 2; names UNVERIFIED.",
    }
    return schema


def extend_output_schema(base: Mapping[str, Any], settings: DecisionSettings = DEFAULT_SETTINGS) -> dict[str, Any]:
    """A copy of the S09 output schema with the four blocks, the two validity codes, the closed action list and the abstention rule (invariant I6)."""
    schema = copy.deepcopy(dict(base))
    if settings.s09_contract != "adopt":
        return schema
    schema["properties"].update(block_schemas())
    item = schema["properties"]["abstentions"]["items"]["properties"]
    codes = list(item["code"]["enum"])
    item["code"]["enum"] = codes + [c for c in (*vocab.SB9_ABSTENTION_CODES, vocab.NOT_REPLAYABLE_CODE) if c not in codes]
    item["resolves_with"]["items"]["properties"]["action"] = {"type": "string", "enum": closed_actions()}
    schema["allOf"] = [
        *schema.get("allOf", []),
        {
            "if": {"properties": {"decision": {"const": "abstain"}}, "required": ["decision"]},
            "then": {"not": {"anyOf": [{"required": ["reach_map"]}, {"required": ["oligo_criteria"]}]}},
        },
    ]
    return schema


def placeholders(text: str) -> list[str]:
    """The `{field}` names a fixed text needs, in order of first use."""
    seen: list[str] = []
    for _, name, _, _ in string.Formatter().parse(text):
        if name and name not in seen:
            seen.append(name)
    return seen


def text_catalogue() -> list[dict[str, Any]]:
    """The A10 catalogue of the 24 SB9 texts: id, kind, step row, prefix, placeholders, closed `resolves_with` tokens and a digest of the wording.
    The digest is over the text bytes (`text_digest`), so a change of wording is visible in review. Sorted by id."""
    rows = []
    for text_id in sorted(vocab.TEMPLATES):
        item = vocab.TEMPLATES[text_id]
        text = str(item["text"])
        rows.append(
            {
                "text_id": text_id,
                "kind": item["kind"],
                "row": item["row"],
                "prefix": text_id.split("-")[0] if text_id.split("-")[0] in PREFIXES else None,
                "placeholders": placeholders(text),
                "resolves_with": list(item.get("resolves_with", [])),  # type: ignore[call-overload]
                "text_digest": hashlib.sha256(text.encode("utf-8")).hexdigest(),
            }
        )
    return rows


def check_catalogue() -> list[str]:
    """Problems in the catalogue (empty list: none). Counts follow SB9 section 5: 24 texts, 20 flag codes, 2 abstention codes, 2 notes."""
    problems: list[str] = []
    rows = text_catalogue()
    kinds = [r["kind"] for r in rows]
    if len(rows) != EXPECTED_COUNTS["texts"]:
        problems.append(f"{len(rows)} texts, expected {EXPECTED_COUNTS['texts']}")
    if kinds.count("note") != EXPECTED_COUNTS["notes"]:
        problems.append("note count differs from SB9 section 5")
    coded = {r["text_id"] for r in rows if r["kind"] != "note"}
    if coded != set(vocab.FLAG_CODES) | set(vocab.SB9_ABSTENTION_CODES):
        problems.append("the coded texts and the code lists disagree")
    if len(vocab.FLAG_CODES) != EXPECTED_COUNTS["flag_codes"] or len(vocab.SB9_ABSTENTION_CODES) != EXPECTED_COUNTS["abstention_codes"]:
        problems.append("flag or abstention code count differs from SB9 section 5")
    allowed = set(closed_actions())
    for row in rows:
        if any(a not in allowed or not ACTION_PATTERN.match(a) for a in row["resolves_with"]):
            problems.append(f"{row['text_id']}: a resolves_with token is outside the closed list")
        if row["kind"] in ("flag", "refusal") and row["prefix"] is None:
            problems.append(f"{row['text_id']}: prefix is not one of S09A to S09D")
    return problems


def contract_report(base_input: Mapping[str, Any], base_output: Mapping[str, Any], settings: DecisionSettings = DEFAULT_SETTINGS) -> dict[str, Any]:
    """What the contract edit changed, as counts and digests, with the DEFAULT_ASSUMED label. The extended schemas themselves are not embedded."""

    def digest(doc: Mapping[str, Any]) -> str:
        return hashlib.sha256(json.dumps(doc, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()

    new_in, new_out = extend_input_schema(base_input, settings), extend_output_schema(base_output, settings)
    return {
        "block": "contract",
        "input_schema_changed": digest(new_in) != digest(base_input),
        "output_schema_changed": digest(new_out) != digest(base_output),
        "extended_input_digest": digest(new_in),
        "extended_output_digest": digest(new_out),
        "closed_actions": closed_actions(),
        "catalogue_rows": len(text_catalogue()),
        "catalogue_problems": check_catalogue(),
        "assumptions": assumptions(settings, "S09-contract"),
    }


__all__ = [
    "ACTION_PATTERN",
    "block_schemas",
    "check_catalogue",
    "closed_actions",
    "contract_report",
    "extend_input_schema",
    "extend_output_schema",
    "placeholders",
    "text_catalogue",
]
