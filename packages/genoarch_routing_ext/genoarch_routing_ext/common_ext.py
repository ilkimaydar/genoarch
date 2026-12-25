"""Shared pieces of the routing extensions: sealed outputs, the extension abstention, the wording lint and small helpers.

The envelope, the hash scheme and the stand-in lint come from `genoarch_routing.common` (import, never a copy). This module adds what the extensions need on
top: a `default_assumed` field on every output built under a recommended default, an abstention builder for the reasons the specifications do not give, and
a wider forbidden-wording scan (R13 brief item 11).

Nothing here reads a clock, a file, an environment variable or the network.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence

from genoarch_routing.common import NOTICE, RoutingError, envelope, scope_lint, seal, verify_hash
from genoarch_schema import sha256_hex

__all__ = [
    "EXT_NOTICE",
    "RESOLVES_TOKEN",
    "WORD_CLASSES",
    "RoutingError",
    "ext_abstention",
    "ext_output",
    "parse_day",
    "scan_words",
    "verify_hash",
    "wording_findings",
]

EXT_NOTICE = NOTICE
RESOLVES_TOKEN = re.compile(r"^[a-z][a-z0-9_]{1,47}$")  # IFC04 TH12: the lower-case token pattern of the shipped schema


# The forbidden classes of R13 brief item 11, as word-boundary patterns built from fragments so that no string of this file matches a scan of itself.
def _rx(*fragments: str) -> "re.Pattern[str]":
    return re.compile("".join(fragments), re.IGNORECASE)


WORD_CLASSES: Dict[str, "re.Pattern[str]"] = {
    "dx_word": _rx(r"\bdia", r"gnos\w*"),
    "tx_word": _rx(r"\b(trea", r"t(ment|ments|ing)?|the", r"rap\w*)\b"),
    "dose_word": _rx(r"\b(do", r"s(e|es|ing|age)|mg/", r"kg|m", r"cg)\b"),
    "readiness_word": _rx(r"\bpatient-", r"ready\b"),
    "care_setting_word": _rx(r"\bclin", r"ical(ly)?\b"),
    "assurance_word": _rx(r"\bsa", r"fe(ty|ly)?\b"),
    "variant_call_word": _rx(r"\bpatho", r"genic\w*"),
}


def scan_words(node: Any, *, skip_keys: Iterable[str] = ()) -> List[str]:
    """The classes of forbidden wording found in a tree of strings (keys included), never the strings. `skip_keys` names top-level keys copied from a person."""
    skip = set(skip_keys)
    if isinstance(node, Mapping) and skip:
        node = {key: value for key, value in node.items() if key not in skip}
    found: List[str] = []

    def walk(value: Any) -> None:
        if isinstance(value, str):
            for name, pattern in WORD_CLASSES.items():
                if pattern.search(value) and name not in found:
                    found.append(name)
        elif isinstance(value, Mapping):
            for key, item in value.items():
                walk(str(key))
                walk(item)
        elif isinstance(value, (list, tuple, set, frozenset)):
            for item in value:
                walk(item)

    walk(node)
    return sorted(found)


def wording_findings(node: Any, *, skip_keys: Iterable[str] = ()) -> List[str]:
    """`scan_words` plus the stand-in lint of `genoarch_routing` (sequence runs, dose words, diagnosis and pathogenic words): sorted, de-duplicated classes."""
    return sorted(set(scan_words(node, skip_keys=skip_keys)) | set(scope_lint(node, skip_keys=skip_keys)))


def ext_abstention(reason: str, detail: str, next_action: str, resolves_with: str, statistic: Optional[Mapping[str, float]] = None) -> Dict[str, Any]:
    """An abstention for a reason that `genoarch_routing` does not template: `reason`, `detail`, `statistic`
    (floats), `next_action`, `resolves_with` (a token)."""
    if not RESOLVES_TOKEN.match(resolves_with):
        raise RoutingError("resolves_with is not a lower-case token")
    return {
        "reason": reason,
        "detail": detail,
        "statistic": {name: float(value) for name, value in sorted((statistic or {}).items())},
        "next_action": next_action,
        "resolves_with": resolves_with,
    }


def ext_output(
    status: str,
    notes: Sequence[Mapping[str, Any]],
    *,
    cascade_status: str = "ANSWERED",
    abstention: Optional[Mapping[str, Any]] = None,
    pins: Iterable[Mapping[str, Any]] = (),
    knowledge_asof: Optional[str] = None,
    **extra: Any,
) -> Dict[str, Any]:
    """A sealed S08 envelope with `default_assumed` (the labels of the defaults taken) and the per-output fields. `output_hash` follows the package scheme."""
    return seal(
        envelope(
            status,
            cascade_status=cascade_status,
            abstention=abstention,
            pins=pins,
            knowledge_asof=knowledge_asof,
            default_assumed=[dict(note) for note in notes],
            **extra,
        )
    )


_DIGITS_TO_LETTERS = str.maketrans("0123456789", "ghijklmnop")


def opaque_id(prefix: str, body: Any, length: int) -> str:
    """`prefix` + the first `length` characters of the canonical hash of `body`, with the digits written as letters.

    The consent model refuses an id that holds nine digits in a row (it reads that as a personal identifier), and a plain hex slice can hold such a run. Writing
    the digits 0 to 9 as the letters g to p keeps an id deterministic and never digit-like.
    """
    return prefix + sha256_hex(body)[:length].translate(_DIGITS_TO_LETTERS)


def parse_day(value: Any) -> date:
    """A `date` from a date, a datetime or an ISO date or timestamp string. The caller's own value: this package never reads a clock."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        raise RoutingError("a day is not an ISO date") from None
