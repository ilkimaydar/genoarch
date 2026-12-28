"""Shared test helpers: the worked-example input and small builders. Every value is synthetic."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


def example_input() -> dict[str, Any]:
    """A fresh copy of the worked-example input."""
    return copy.deepcopy(json.loads((EXAMPLES / "worked_example.input.synthetic.json").read_text(encoding="utf-8")))
