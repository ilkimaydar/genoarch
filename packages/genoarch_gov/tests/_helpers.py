"""Shared helpers for the genoarch_gov tests. Every record here is SYNTHETIC (no real person, protocol or approval)."""
from __future__ import annotations

import copy
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

import genoarch_gov as gov
from genoarch_schema.canonical import sha256_hex

PACKAGE_DIR = Path(__file__).resolve().parent.parent
EXAMPLES = PACKAGE_DIR / "examples" / "sf1_cgr"
GOLDEN = Path(__file__).resolve().parent / "golden"
NOW = datetime(2026, 12, 23, 12, 0, 0, tzinfo=timezone.utc)  # the SF1 gate clock
T0 = "2026-12-01T09:00:00Z"
DUO_RELEASE = "2021-02-23"
NAMES = (
    "cgr_c0_public_case", "cgr_c1_deidentified", "cgr_c2_limited_dataset", "cgr_c3_identifiable_local", "cgr_controlled_access",
    "cgr_c1_institution_hosted",
)
STAGE_ACTIONS = ("egress", "persistence", "model_call", "purpose", "licence_use", "export")
ALL_ACTIONS = (*STAGE_ACTIONS, "class_change")
# One request per action that the gate can read; used where only the record decides.
BASE_CONTEXT: dict[str, dict[str, Any]] = {
    "egress": {"level": "E0"},
    "persistence": {"where": "local"},
    "model_call": {"kind": "local_only"},
    "purpose": {"purpose": "research"},
    "licence_use": {"licence_class": "A"},
    "export": {"sharing_level": 1},
    "class_change": {"to_class": "C3"},
}
# The key used by the signing tests. A named placeholder, not a secret: it protects nothing.
TEST_KEY_PLACEHOLDER = b"YOUR_TEST_KEY_HERE_NOT_A_SECRET"


def load_example(name: str) -> dict[str, Any]:
    with open(EXAMPLES / (name + ".synthetic.json"), encoding="utf-8") as handle:
        return json.load(handle)


def all_examples() -> dict[str, dict[str, Any]]:
    return {name: load_example(name) for name in NAMES}


def invalid_cases() -> list[dict[str, Any]]:
    with open(EXAMPLES / "cgr_invalid_cases.synthetic.json", encoding="utf-8") as handle:
        return json.load(handle)


def hash_of(rec: dict[str, Any]) -> str:
    body = copy.deepcopy(rec)
    body["audit"].pop("entry_hash", None)
    return sha256_hex(body)


def finalize(rec: dict[str, Any]) -> dict[str, Any]:
    rec["audit"]["entry_hash"] = hash_of(rec)
    return rec


def mutate(rec: dict[str, Any], fn: Callable[[dict[str, Any]], Any]) -> dict[str, Any]:
    out = copy.deepcopy(rec)
    fn(out)
    return finalize(out)


def duo_item(perm: str, *mods: str) -> dict[str, Any]:
    return {"id": perm, "version": DUO_RELEASE, "modifiers": [{"id": m} for m in mods]}


def with_duo(rec: dict[str, Any], perm: str, *mods: str, params: Optional[dict[str, Any]] = None, **fields: Any) -> dict[str, Any]:
    """The record with one DUO item (and optional params and top-level field replacements), re-sealed."""

    def apply(x: dict[str, Any]) -> None:
        x["use_limits"]["duo"] = [duo_item(perm, *mods)]
        for key, value in (params or {}).items():
            x["use_limits"]["params"][key] = value
        for key, value in fields.items():
            x[key] = value

    return mutate(rec, apply)


def att(n: int, scope: str = "intake", at: str = T0) -> dict[str, Any]:
    return {
        "attestation_id": "att_synth%05d" % n, "attested_by": "usr_synth00001", "attested_at": at, "scope": scope,
        "consent_basis": "ethics_committee_decision", "jurisdiction": "US", "ethics_ref": "SYNTH-IRB-0001", "expires_at": None, "revoked_at": None,
        "statement_sha256": hashlib.sha256(("synthetic wording v1 " + scope).encode("utf-8")).hexdigest(), "wording_version": 1,
        "session_kind": "interactive_human",
    }


def next_version(
    old: dict[str, Any], fn: Callable[[dict[str, Any]], Any], *, fresh_at: Optional[str] = None, created_at: Optional[str] = None
) -> dict[str, Any]:
    """The next version of a record: version plus one, chained to the old entry hash, optionally with a fresh amendment_widen attestation."""
    new = copy.deepcopy(old)
    fn(new)
    new["record_version"] = old["record_version"] + 1
    new["audit"]["prev_hash"] = old["audit"]["entry_hash"]
    if created_at:
        new["created_at"] = created_at
    if fresh_at:
        new["attestations"].append(att(90 + new["record_version"], scope="amendment_widen", at=fresh_at))
    return finalize(new)


def decide(rec: Any, action: Any, ctx: Any = None, profile: Any = None, now: Optional[datetime] = None) -> "gov.Decision":
    return gov.check(rec, action, ctx, profile, now=now if now is not None else NOW)


def code_of(decision: "gov.Decision") -> str:
    return decision.code.value if decision.code else "OK"
