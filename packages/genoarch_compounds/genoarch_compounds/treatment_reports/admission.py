"""Admission for 11e (SB10 section 8.2 gates G02 and G04; backlog SB10-02, the offline part).

Compound names enter only from the same run's S11 result; an id must have the ChEMBL shape; a synthetic id is refused in production; a structure,
molfile or sequence
field is refused. The purpose gate is the governance gate of `genoarch_gov`, called with the `drug_development_research` purpose: it is composed
here by import, never
copied. This module accepts no terms and decides no consent: it reads the answer the gate gives.
"""

import re
from typing import Any, Iterable, Mapping, Optional, Set

from ..scope import forbidden_keys

_CHEMBL_ID = re.compile(r"^CHEMBL[0-9]+$")
_SYNTHETIC_ID = re.compile(r"^SYN-")


class AdmissionRefused(ValueError):
    """An input the stage will not read. `code` names the gate rule; the message never echoes the input."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def admit_names(names: Mapping[str, str], s11_compound_ids: Iterable[str], *, production: bool = False) -> None:
    """Every id must come from the same run's S11 result and have a valid shape; a synthetic id is refused when `production` is true (G02)."""
    known: Set[str] = set(s11_compound_ids)
    for compound in names.values():
        if compound not in known:
            raise AdmissionRefused("ADMIT_NOT_FROM_S11_RUN")
        if _SYNTHETIC_ID.match(compound):
            if production:
                raise AdmissionRefused("ADMIT_SYNTHETIC_ID_IN_PRODUCTION")
        elif not _CHEMBL_ID.match(compound):
            raise AdmissionRefused("ADMIT_BAD_COMPOUND_ID")


def admit_payload(payload: Any) -> None:
    """Refuse a request body that carries a structure, molfile, sequence or dose-like key at any depth (G02: no structure field; run-state edges only)."""
    if forbidden_keys(payload):
        raise AdmissionRefused("ADMIT_FORBIDDEN_FIELD")


def purpose_gate(record: Mapping[str, Any], *, now: Any, profile: Optional[Any] = None) -> Any:
    """The governance gate's answer for the purpose `drug_development_research` (G04). `now` is an aware datetime the caller supplies.

    Returns the `genoarch_gov` Decision. A verdict other than allow or allow_with_conditions means the stage returns DENIED with no outbound
    request; this function
    makes none either way.
    """
    import genoarch_gov as gov

    return gov.check(dict(record), "purpose", {"purpose": "drug_development_research"}, profile, now=now)


def purpose_allowed(decision: Any) -> bool:
    """True only for allow and allow_with_conditions; deny and needs_human both stop the stage."""
    return getattr(decision.verdict, "value", decision.verdict) in ("allow", "allow_with_conditions")
