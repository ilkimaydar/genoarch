"""Small shared helpers: the synthetic header, calendar dates, hex digests, issues and the hash function used everywhere.

The hash rule follows IFC04 theme TH11 (option a): one canonical form for every package, taken from `genoarch_dag.hashing` (the same rule as
`genoarch_prov.canonical`). Nothing here reads a clock, a random number or the network.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import date
from typing import Any, Mapping, Optional

from genoarch_dag.hashing import canonical_json, sha256_hex

SYNTHETIC_NOTICE = "SYNTHETIC, not a real person"
RUO_NOTICE = "Research use only. This output is a research record and is not medical advice."
DEFAULT_ASSUMED = "DEFAULT_ASSUMED"

_DATE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class Issue:
    """One validation finding: a stable code, the path of the offending value and a short message."""

    code: str
    path: str
    message: str

    def to_dict(self) -> dict[str, str]:
        return {"code": self.code, "path": self.path, "message": self.message}


def is_iso_date(text: Any) -> bool:
    """True for a real calendar date written YYYY-MM-DD."""
    if not isinstance(text, str) or not _DATE.match(text):
        return False
    try:
        date(int(text[0:4]), int(text[5:7]), int(text[8:10]))
    except ValueError:
        return False
    return True


def parse_date(text: str) -> date:
    """Parse YYYY-MM-DD; raise ValueError for any other shape (the standard library accepts more shapes on newer Pythons). The message is fixed: it never
    repeats the text it was given (VER20-07)."""
    if not is_iso_date(text):
        raise ValueError("not a calendar date written YYYY-MM-DD")
    return date(int(text[0:4]), int(text[5:7]), int(text[8:10]))


def is_sha256(text: Any) -> bool:
    """True for 64 lower-case hex characters."""
    return isinstance(text, str) and bool(_SHA256.match(text))


def label_digest(label: str) -> str:
    """SHA-256 of a label string. Synthetic fixtures use it so that no digest stands for a real file."""
    return hashlib.sha256(label.encode("utf-8")).hexdigest()


def doc_digest(obj: Any) -> str:
    """SHA-256 of the canonical JSON of an object (IFC04 TH11)."""
    return sha256_hex(obj)


def canon(obj: Any) -> str:
    """Canonical JSON text (IFC04 TH11)."""
    return canonical_json(obj)


def gap_days(asof: date, released: Optional[str]) -> Optional[int]:
    """The as-of date minus a release date, in days; negative when the release postdates the as-of date; None for an undated release."""
    if released is None:
        return None
    return (asof - parse_date(released)).days


def get_path(node: Any, parts: list[str]) -> list[Any]:
    """Every value found at a dotted path; a part ending in [] walks a list. A missing step gives [None]. Used by the manifest checklist."""
    if not parts:
        return [node]
    head, rest = parts[0], parts[1:]
    many = head.endswith("[]")
    name = head[:-2] if many else head
    if not isinstance(node, Mapping) or name not in node:
        return [None]
    value = node[name]
    if many:
        if not isinstance(value, (list, tuple)) or not value:
            return [None]
        found: list[Any] = []
        for item in value:
            found.extend(get_path(item, rest))
        return found
    return get_path(value, rest)
