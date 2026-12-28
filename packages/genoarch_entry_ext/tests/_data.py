"""Shared test data: the synthetic examples of the sibling packages, read from their ``examples/`` folders (relative to this repository)."""

import json
from pathlib import Path

PACKAGES = Path(__file__).resolve().parents[2]
AT = "2026-12-25T10:00:00Z"


def entry_example(name: str):
    """One of ``genoarch_entry``'s synthetic example inputs (SYNTHETIC header kept in the file)."""
    return json.loads((PACKAGES / "genoarch_entry" / "examples" / name).read_text(encoding="utf-8"))
