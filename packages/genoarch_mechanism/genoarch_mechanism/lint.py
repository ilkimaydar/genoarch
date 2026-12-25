"""A stand-in wording lint for S06 output (the production guard is the forbidden-content module of the scope-guard audit, which this is not).

It walks every string of an output and reports the ones that hold a word from `FORBIDDEN_WORDS`. Word boundaries are checked, case is ignored, and the fixed
research-use-only notice is the only text exempt from nothing: it holds none of the words. The lint is a test aid and does not replace a human reading.
"""

from __future__ import annotations

import re
from typing import Any

from .constants import FORBIDDEN_WORDS

_PATTERNS = [(word, re.compile(r"(?<![A-Za-z])" + re.escape(word) + r"(?![A-Za-z])", re.IGNORECASE)) for word in FORBIDDEN_WORDS]


def strings_of(node: Any, path: str = "$") -> list[tuple[str, str]]:
    """Every (path, string) in a JSON-like tree, keys included."""
    if isinstance(node, str):
        return [(path, node)]
    out: list[tuple[str, str]] = []
    if isinstance(node, dict):
        for key, value in node.items():
            out.extend(strings_of(key, f"{path}.<key>"))
            out.extend(strings_of(value, f"{path}.{key}"))
    elif isinstance(node, (list, tuple)):
        for index, value in enumerate(node):
            out.extend(strings_of(value, f"{path}[{index}]"))
    return out


def forbidden_hits(node: Any) -> list[tuple[str, str]]:
    """(path, word) for every forbidden word found in the tree; an empty list means none."""
    return [(path, word) for path, text in strings_of(node) for word, pattern in _PATTERNS if pattern.search(text)]
