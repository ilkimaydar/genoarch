"""Exceptions shared by the provenance modules, and the check that keeps an email address or credential out of every message they raise."""
from __future__ import annotations

import re

_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
# Heuristic backstop for well-known credential shapes; it is not a de-identification claim (A9).
_TOKENS = re.compile(
    r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|hf_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|xox[baprs]-[A-Za-z0-9-]{10,})\b"
)
WITHHELD = "<withheld: looks like an email address or a credential>"


def looks_sensitive(text: str) -> bool:
    """True when text contains something shaped like an email address or a well-known credential (a heuristic backstop, not de-identification)."""
    return _EMAIL.search(text) is not None or _TOKENS.search(text) is not None


def redact(text: str) -> str:
    """The text itself, or ``WITHHELD`` when it looks sensitive. Messages and paths that may echo caller data pass through this."""
    return WITHHELD if looks_sensitive(text) else text


class ProvError(Exception):
    """Base class for provenance errors. String arguments are redacted, so a message never echoes an address or credential."""

    def __init__(self, *args: object) -> None:
        super().__init__(*(redact(a) if isinstance(a, str) else a for a in args))


class CrateError(ProvError):
    """A run record cannot be exported as a run crate (unknown RO-Crate version, or required fields missing)."""
