"""Canary scan: plant a recognisable string, then look for it in every place it must not reach, in up to six encodings.

The six forms are the plain text, lower case, upper case, base64, percent-encoded and hex of the UTF-8 bytes (SX2 section 8, AT-7: "canaries absent from
export, log and record in up to six encodings"). Forms that coincide (a string with no letters, say) count once. The scan reports which canaries were
found by position in the list you passed, never the canary text, so a report that is kept or shown cannot spread it.

Limits, stated so nobody reads more into a pass: a base64 canary is searched only as a whole string at one alignment, so a canary embedded at another
alignment inside a longer base64 blob would pass; other encodings (compression, ROT13, splitting across fields) are not tried.
"""
import base64
import json
import urllib.parse
from typing import Any, FrozenSet, Iterable, List


def canary_forms(canary: str) -> FrozenSet[str]:
    """The distinct forms of one canary that the scan looks for."""
    raw = canary.encode("utf-8")
    forms = {
        canary,
        canary.lower(),
        canary.upper(),
        base64.b64encode(raw).decode("ascii"),
        urllib.parse.quote(canary),
        raw.hex(),
    }
    return frozenset(forms)


def canary_hits(text: str, canaries: Iterable[str]) -> List[int]:
    """Indexes (in `canaries`) of the canaries that appear in `text` in any of their forms. Empty canaries are ignored."""
    found: List[int] = []
    for index, canary in enumerate(canaries):
        if canary and any(form in text for form in canary_forms(canary)):
            found.append(index)
    return found


def as_text(obj: Any) -> str:
    """One text for a JSON-like value (sorted keys, non-ASCII kept), so a scan looks at every key and value."""
    return obj if isinstance(obj, str) else json.dumps(obj, sort_keys=True, ensure_ascii=False, default=str)
