"""Tokenising and case helpers shared by the dictionary, guard and residual detectors.

The rules are written so that an ECMAScript port can reproduce them: ASCII and Latin-1/Latin Extended-A letters only, explicit character
classes, no Unicode properties. Offsets are Unicode code points here; a JavaScript port counts UTF-16 code units (see docs/js_port_notes.md).
"""
from __future__ import annotations

import re
from typing import NamedTuple

LETTERS = "A-Za-z\u00c0-\u00d6\u00d8-\u00f6\u00f8-\u017f"
APOS = "'\u2019"
TOKEN = re.compile("[" + LETTERS + "]+(?:[" + APOS + "][" + LETTERS + "]+)?")
LEFT = r"(?<![A-Za-z0-9_])"  # an ASCII word boundary that behaves the same in Python and ECMAScript
RIGHT = r"(?![A-Za-z0-9_])"


class Token(NamedTuple):
    start: int
    end: int
    surface: str


def tokens(text: str) -> list[Token]:
    """Letter tokens with an optional internal apostrophe part (`Children's`, `O'Sullivan`), in text order."""
    return [Token(m.start(), m.end(), m.group(0)) for m in TOKEN.finditer(text)]


def base_form(surface: str) -> str:
    """Lower-case form with a trailing possessive `'s` removed, used for every dictionary and vocabulary lookup."""
    lowered = surface.lower()
    for mark in ("'s", "\u2019s"):
        if lowered.endswith(mark) and len(lowered) > 3:
            return lowered[: -len(mark)]
    return lowered


def is_capitalised(surface: str) -> bool:
    """True when the first letter is upper case (`Smith`, `SMITH`, `McDonald`)."""
    return bool(surface) and surface[0].isupper()


def is_all_caps(surface: str) -> bool:
    letters = [c for c in surface if c.isalpha()]
    return len(letters) >= 2 and all(c.isupper() for c in letters)


def gap_is(text: str, left: Token, right: Token, allowed: tuple[str, ...] = (" ", "-")) -> bool:
    """True when exactly one of the `allowed` separator strings lies between two tokens."""
    return text[left.end:right.start] in allowed
