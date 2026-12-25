"""Shared pieces of the extension package: notice, immutable model base, the wording lint and the output digest.

Research use only. Every output of this package carries `NOTICE`. Nothing here reads a clock, the network or the environment.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any, Dict, List, Optional

from genoarch_mito_validity import digest_of, dump
from pydantic import BaseModel, ConfigDict

SYNTHETIC_HEADER = "SYNTHETIC, not a real person"
UNVERIFIED = "UNVERIFIED"
NOTICE = (
    "Research use only. Research triage for a person to review. Candidate labels, states and tiers come from stated rules or expert assertions, "
    "carry no points and are not a decision about any person."
)

# Words the scope guard keeps out of everything this package can emit (task brief for IMP63 and _BRIEF_impl_r13.md item 11). A lexical stand-in for the
# production guard (skill udp-scope-guard-audit). `dosage` is not matched: it is the ClinGen dataset name the plan uses, not a recommendation of an amount.
FORBIDDEN_PATTERNS = (
    r"diagnos\w*",
    r"treatments?",
    r"dos(?:e|es|ing)",
    r"patient[- ]ready",
    r"clinical results?",
    r"safe",
    r"cure[sd]?",
    r"curing",
)
_FORBIDDEN = re.compile(r"\b(?:" + "|".join(FORBIDDEN_PATTERNS) + r")\b", re.IGNORECASE)


class Strict(BaseModel):
    """Immutable model that refuses unknown fields; the base of every contract model in this package."""

    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)


def wording_hits(value: Any, path: str = "$") -> List[str]:
    """Paths of strings (dictionary keys included) that hold a forbidden word. Walks dicts, lists, tuples and models. A lint, not a guard."""
    found: List[str] = []
    if isinstance(value, BaseModel):
        return wording_hits(dump(value), path)
    if isinstance(value, str):
        found.extend(f"{path}: {match.group(0).lower()}" for match in _FORBIDDEN.finditer(value))
    elif isinstance(value, dict):
        for name in sorted(value, key=str):
            found.extend(wording_hits(str(name), f"{path}.<key>"))
            found.extend(wording_hits(value[name], f"{path}.{name}"))
    elif isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            found.extend(wording_hits(item, f"{path}[{index}]"))
    return found


def stamp(body: Dict[str, Any]) -> str:
    """SHA-256 of a body, the digest every output carries (the one hashing rule of `genoarch_mito_validity`)."""
    return digest_of(body)


_DATE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")


def check_date(text: Optional[str], name: str = "date") -> Optional[str]:
    """None passes; anything else must be a real calendar date written YYYY-MM-DD, else ValueError (the message names the field and never echoes the value)."""
    if text is None:
        return None
    if not isinstance(text, str) or not _DATE.match(text):
        raise ValueError(f"{name} must be a calendar date written YYYY-MM-DD")
    try:
        date.fromisoformat(text)
    except ValueError:
        raise ValueError(f"{name} is not a real calendar date") from None
    return text


class InputRefused(ValueError):
    """An input that does not fit a model. The message lists field paths and error kinds only, never the refused value (review finding VER12-016)."""


def validate_input(model: Any, data: Any) -> Any:
    """`model.model_validate(data)`; a failure raises `InputRefused` with field paths and kinds, so a refused value is not echoed back."""
    from pydantic import ValidationError

    try:
        return model.model_validate(data)
    except ValidationError as exc:
        kinds = "; ".join(f"{'.'.join(str(p) for p in err['loc']) or '<input>'}: {err['type']}" for err in exc.errors(include_input=False, include_url=False))
        raise InputRefused(f"input refused ({exc.error_count()} problem(s)): {kinds}") from None
