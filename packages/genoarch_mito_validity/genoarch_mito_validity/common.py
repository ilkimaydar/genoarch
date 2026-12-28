"""Shared pieces of the SB3 package: notice, base model, abstention shape, digests, dates and the scope-guard lint.

Source: SB3 sections 2 and 5 (abstention shape `code, message, resolves_with`; verdict words as in S04 section 2, because SB3 section 2 lists none).
Research use only: every output carries `RUO_NOTICE`. Nothing here reads a clock, the network or the environment.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

from genoarch_prov import NOTICE as PROV_NOTICE
from genoarch_schema import sha256_hex
from pydantic import BaseModel, ConfigDict, field_validator

RUO_NOTICE = PROV_NOTICE + " Research triage for a person to review; evidence candidates are labels and carry no points."
VERDICTS = ("complete", "partial", "abstained")  # S04 section 2; SB3 section 2 does not list the words
_TOKEN = re.compile(r"^[a-z][a-z0-9_]{1,47}$")
_DATE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
_DIGEST = re.compile(r"^[0-9a-f]{64}$")

# Stand-in for the production forbidden-content guard (skill udp-scope-guard-audit): a plain lexical sweep over every string an output holds.
FORBIDDEN_STEMS = (
    "diagnos",
    "patient-ready",
    "patient ready",
    "pathogenic call",
    "treatment",
    "therapy",
    "prescri",
    "drug dos",
    "clinical decision",
    "actionable",
)


class Strict(BaseModel):
    """Immutable model that refuses unknown fields; the base of every contract model in this package."""

    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True, populate_by_name=True, hide_input_in_errors=True)


class ResolveItem(Strict):
    """One thing that would resolve an abstention: an action token and an optional quantity (the shape `genoarch_interop` calls code_message_resolves)."""

    action: str
    quantity: Optional[float] = None

    @field_validator("action")
    @classmethod
    def _action_is_token(cls, value: str) -> str:
        if not _TOKEN.match(value):
            raise ValueError("an action is a lower-case token of 2 to 48 characters")
        return value


class Abstention(Strict):
    """SB3 abstention entry. `subject` names a variant or gene when the abstention concerns one (S20 uses `event?` the same way)."""

    code: str
    message: str
    resolves_with: Tuple[ResolveItem, ...] = ()
    subject: Optional[str] = None


def make_abstention(code: str, message: str, *actions: str, subject: Optional[str] = None) -> Abstention:
    """Build an abstention from a code, the message text and the action tokens that would resolve it."""
    return Abstention(code=code, message=message, resolves_with=tuple(ResolveItem(action=a) for a in actions), subject=subject)


def digest_of(value: Any) -> str:
    """SHA-256 (hex) of the canonical JSON of a value, from `genoarch_schema`; the one hashing rule of this package."""
    return sha256_hex(value)


def is_digest(text: Any) -> bool:
    """True for 64 lower-case hexadecimal characters."""
    return isinstance(text, str) and bool(_DIGEST.match(text))


def parse_date(text: Any, name: str = "date") -> date:
    """A real calendar date written YYYY-MM-DD, else ValueError (the message names the field, never echoes a long input)."""
    if not isinstance(text, str) or not _DATE.match(text):
        raise ValueError(f"{name} must be a calendar date written YYYY-MM-DD")
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"{name} is not a real calendar date") from exc


def check_date_field(value: Optional[str], name: str) -> Optional[str]:
    """Validator body for optional date fields: None passes, anything else must be a real YYYY-MM-DD date."""
    if value is not None:
        parse_date(value, name)
    return value


def dump(model: BaseModel) -> Dict[str, Any]:
    """JSON-ready dictionary of a model (tuples become lists), the form that is hashed and written to golden files."""
    return model.model_dump(mode="json", by_alias=True)


def scope_findings(value: Any, path: str = "$") -> List[str]:
    """Paths of strings that hold a forbidden stem (case-insensitive). Walks dicts, lists and tuples. A lint, not a guard."""
    found: List[str] = []
    if isinstance(value, str):
        low = value.lower()
        for stem in FORBIDDEN_STEMS:
            if stem in low:
                found.append(f"{path}: {stem}")
    elif isinstance(value, dict):
        for name in sorted(value, key=str):
            found.extend(scope_findings(value[name], f"{path}.{name}"))
    elif isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            found.extend(scope_findings(item, f"{path}[{index}]"))
    return found
