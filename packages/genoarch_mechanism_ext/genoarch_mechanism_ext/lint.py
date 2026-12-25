"""Wording and identifier scans for every string this package can emit (research use only; a stand-in for the production scope guard).

The word list follows the scope rules of the R12 and R13 briefs: no diagnosis, treatment, dose, "patient-ready", "clinical", "safe", "pathogenic call for
care", and (S07 section 12) never "excluded", "benign" or "ruled out" for a candidate. Absence of evidence is never reported as safety. The scan is a test
aid; a human reading of the wording is still needed (decision OD-055).
"""

from __future__ import annotations

import re
from typing import Any

from genoarch_schema.case import find_identifier_keys, identifier_shape

FORBIDDEN = (
    "diagnosis",
    "diagnostic",
    "diagnose",
    "treatment",
    "therapy",
    "therapeutic",
    "dose",
    "dosage",
    "prescribe",
    "patient-ready",
    "patient ready",
    "clinical",
    "clinically",
    "safe",
    "safety",
    "pathogenic call",
    "excluded",
    "ruled out",
    "benign",
    "drug design",
)
_PATTERNS = [(word, re.compile(r"(?<![A-Za-z])" + re.escape(word) + r"(?![A-Za-z])", re.IGNORECASE)) for word in FORBIDDEN]


def strings_of(node: Any, path: str = "$") -> list[tuple[str, str]]:
    """Every (path, string) of a JSON-like tree, keys included."""
    if isinstance(node, str):
        return [(path, node)]
    found: list[tuple[str, str]] = []
    if isinstance(node, dict):
        for key, value in node.items():
            found.extend(strings_of(key, f"{path}.<key>"))
            found.extend(strings_of(value, f"{path}.{key}"))
    elif isinstance(node, (list, tuple)):
        for index, value in enumerate(node):
            found.extend(strings_of(value, f"{path}[{index}]"))
    return found


def wording_hits(node: Any, allow: tuple[str, ...] = (), allow_text: tuple[str, ...] = ()) -> list[tuple[str, str]]:
    """(path, word) for each forbidden word found in the tree, skipping words in `allow` and whole strings in `allow_text` (the standard notice, which
    names what the output is not). An empty list means none."""
    return [
        (path, word) for path, text in strings_of(node) if text not in allow_text for word, pattern in _PATTERNS if word not in allow and pattern.search(text)
    ]


def identifier_hits(node: Any) -> list[tuple[str, str]]:
    """(path, kind) for each string shaped like an email address, government number, record number or phone number, plus identifier-like key names.

    The kind is a class name, never the text, so a report that lists hits does not spread them."""
    hits = [(path, kind) for path, text in strings_of(node) if (kind := identifier_shape(text, digit_runs=False, phone=False)) is not None]
    hits.extend(("$", f"key:{stem}") for stem in find_identifier_keys(node))
    return hits
