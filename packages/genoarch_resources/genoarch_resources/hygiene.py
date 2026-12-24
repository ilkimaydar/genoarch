"""Identifier hygiene: find strings that must never sit in a register, a document or a request.

Classes follow the skill ``udp-identifier-hygiene``: an email address, an institutional library-proxy host, an API-key
prefix followed by at least 16 characters (not in the middle of a word, so ``task-specific-annotation`` is not a key). The patterns are
built from fragments so that this file never matches itself.
Functions return the class of string found, never the string.
"""

import re
from typing import List

_AT = "@"
_EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+" + _AT + r"[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}")
_PROXY_HOST = re.compile("idm" + r"\.oclc" + r"\.org", re.IGNORECASE)
_TOKEN_PREFIXES = re.compile(
    r"(?<![A-Za-z0-9])(?:hf" + "_|sk" + "-|gh[pousr]" + "_|AIza)" + r"[A-Za-z0-9_\-]{16,}",
)
_JWT = re.compile("eyJ" + r"[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}")

_CLASSES = (
    ("email address", _EMAIL),
    ("library-proxy host", _PROXY_HOST),
    ("api-key prefix", _TOKEN_PREFIXES),
    ("web token", _JWT),
)


def scan_text(text: str) -> List[str]:
    """Return the classes of identifier-like strings found in ``text`` (empty list when clean). Never returns the strings."""
    return [name for name, pattern in _CLASSES if pattern.search(text)]
