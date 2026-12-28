"""Attestation liveness and the governance gate (S08 section 4.1 (2), SB7 section 4 8d and D4).

`attestation_is_live` is the pure rule: the scope matches, the attestation is not revoked, and it has not expired on the day asked about. The day is
an argument, never a clock read. Software cannot tell a true attestation from a false one (SB7 section 12): this checks the record, not the person.

`gov_export_decision` composes `genoarch_gov.check(record, "export", ...)`. SPEC CONFLICT (SB7 conflicts table, SF1): `genoarch_gov` accepts the
attestation scopes `level1_terms` and `level2_phenotype_variant` only, so a deposit attestation (`repository_deposit`, SB7-D2 default) is checked here
and the governance gate is asked about sharing level 2, the nearest level that needs a live human attestation. The owner decides SB7-D2.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any, Mapping, Optional, Union

import genoarch_gov as gov

from .contract import ConsentAttestation

AttestationLike = Union[ConsentAttestation, Mapping[str, Any], None]


def _field(att: Union[ConsentAttestation, Mapping[str, Any]], name: str) -> Any:
    return att.get(name) if isinstance(att, Mapping) else getattr(att, name, None)


def _as_date(value: Any) -> Optional[date]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def attestation_is_live(att: AttestationLike, *, scope: str, on: date) -> bool:
    """True when the attestation has this scope, is not revoked, and has not expired on day `on` (`expires_at` on or after `on`). Fails closed."""
    if att is None:
        return False
    try:
        if _field(att, "scope") != scope or _field(att, "revoked_at"):
            return False
        expires = _as_date(_field(att, "expires_at"))
        return expires is not None and expires >= on
    except (TypeError, ValueError):
        return False


def gov_export_decision(record: Mapping[str, Any], *, sharing_level: int, now: datetime) -> Mapping[str, Any]:
    """Ask the governance gate whether an export at this sharing level is allowed for this record, at this (timezone-aware) time.

    Returns a plain mapping `{verdict, code, resolves_with, conditions}`; the verdict is `allow`, `allow_with_conditions`, `needs_human` or `deny`. The
    gate never raises and fails closed. The caller passes the clock reading `now`.
    """
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    decision = gov.check(dict(record), "export", {"sharing_level": sharing_level}, now=now)
    return {
        "verdict": decision.verdict.value,
        "code": decision.code.value if decision.code is not None else None,
        "resolves_with": decision.resolves_with,
        "conditions": list(decision.conditions),
    }


def gate_allows(decision: Mapping[str, Any]) -> bool:
    """Only `allow` and `allow_with_conditions` pass; `needs_human` and `deny` stop the build (SB7 section 4 8d: an unclear case goes to a person)."""
    return decision.get("verdict") in ("allow", "allow_with_conditions")
