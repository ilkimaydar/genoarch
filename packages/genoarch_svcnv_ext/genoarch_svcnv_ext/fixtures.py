"""Reading the example files that ship with the package. The folder is found from this file's own location, so no path is stored anywhere.

A text example starts with the line `SYNTHETIC, not a real person`; `strip_notice` removes that line before a table parser sees the text. A JSON
example carries the
top-level field `synthetic_notice` with the same text; `read_json` refuses a file without it.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .constants import SYNTHETIC_NOTICE

EXAMPLES_DIR = Path(__file__).resolve().parent.parent / "examples"
GOLDEN_DIR = EXAMPLES_DIR / "golden"


class FixtureError(ValueError):
    """An example file is missing its SYNTHETIC marking."""


def strip_notice(text: str) -> str:
    """Remove a leading line equal to the SYNTHETIC notice (and nothing else)."""
    first, sep, rest = text.partition("\n")
    return rest if sep and first.rstrip("\r") == SYNTHETIC_NOTICE else text


def has_notice(text: str) -> bool:
    """True when the first line of a text example is the SYNTHETIC notice."""
    return text.partition("\n")[0].rstrip("\r") == SYNTHETIC_NOTICE


def read_text(name: str) -> str:
    """A text example with its notice line removed; refuses a file that lacks the notice."""
    text = (EXAMPLES_DIR / name).read_text(encoding="utf-8")
    if not has_notice(text):
        raise FixtureError(f"{name}: the first line is not the SYNTHETIC notice")
    return strip_notice(text)


def read_json(name: str) -> Any:
    """A JSON example; refuses a file whose top-level `synthetic_notice` is not the notice."""
    data = json.loads((EXAMPLES_DIR / name).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("synthetic_notice") != SYNTHETIC_NOTICE:
        raise FixtureError(f"{name}: no synthetic_notice field with the SYNTHETIC text")
    return data
