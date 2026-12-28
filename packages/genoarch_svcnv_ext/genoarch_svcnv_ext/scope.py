"""Research-use-only wording scan over every string this package can emit (brief item 11 of the R13 wave; skill udp-scope-guard-audit).

A stand-in for the shared guard (it is not the production lint and not evidence that a text is safe). A word of `FORBIDDEN` is a hit unless a negator
(`not`, `no`, `never`, `nor`, `without`, `neither`, `cannot`) stands in the three tokens before it, which is how the fixed notices say what they are not.
Keys are scanned as well as values.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Any

FORBIDDEN = ("diagnosis", "diagnostic", "diagnose", "treatment", "dose", "doses", "patient-ready", "clinical", "safe", "pathogenic call for care")
NEGATORS = frozenset({"not", "no", "never", "nor", "without", "neither", "cannot", "n't"})
_TOKEN = re.compile(r"[A-Za-z][A-Za-z'-]*")
_WINDOW = 3


def scan_text(text: str) -> list[str]:
    """The forbidden words in `text` that no negator introduces, in order of appearance (a phrase counts once, at its first word)."""
    lowered = text.lower()
    tokens = [(m.group(0).rstrip("'-"), m.start()) for m in _TOKEN.finditer(lowered)]
    hits: list[str] = []
    for word in FORBIDDEN:
        for match in re.finditer(r"(?<![a-z-])" + re.escape(word) + r"(?![a-z-])", lowered):
            before = [tok for tok, pos in tokens if pos < match.start()][-_WINDOW:]
            if not any(tok in NEGATORS or tok.endswith("n't") for tok in before):
                hits.append(word)
    return hits


def walk_strings(obj: Any) -> Iterator[str]:
    """Every string in a nested structure: values, and the keys of mappings."""
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for key, value in obj.items():
            yield from walk_strings(key)
            yield from walk_strings(value)
    elif isinstance(obj, (list, tuple, set, frozenset)):
        for item in obj:
            yield from walk_strings(item)


def scan_object(obj: Any) -> list[tuple[str, str]]:
    """`(word, first 60 characters of the string)` for every unnegated forbidden word in any string of `obj`."""
    out = []
    for text in walk_strings(obj):
        for word in scan_text(text):
            out.append((word, text[:60]))
    return out
