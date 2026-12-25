"""Shared loaders for the tests: the stage outputs are the golden files of the sibling packages, copied unchanged under a SYNTHETIC wrapper."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

FIXTURES = Path(__file__).resolve().parent / "fixtures"
PACKAGES = Path(__file__).resolve().parents[2]
NOTICE = "SYNTHETIC, not a real person"
# The disease id that the S11 example uses (S11 accepts MONDO, ORPHA and EFO; the S09 golden uses the SYNTH prefix, which S11 refuses).
S11_DISEASE = "MONDO:0000000"


def load(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))["outputs"]


def s09_outputs() -> list[dict[str, Any]]:
    return copy.deepcopy(load("s09_outputs.synthetic.json"))


def s09_mondo(index: int = 0) -> dict[str, Any]:
    """A real S09 output whose disease id is swapped for the one the S11 example uses (nothing else changes)."""
    out = s09_outputs()[index]
    out["target"]["disease"]["id"] = S11_DISEASE
    return out


def s10_outputs() -> dict[str, dict[str, Any]]:
    return copy.deepcopy(load("s10_outputs.synthetic.json"))


def s11_output() -> dict[str, Any]:
    return copy.deepcopy(load("s11_output.synthetic.json")[0])


def s14_outputs() -> list[dict[str, Any]]:
    return copy.deepcopy(load("s14_outputs.synthetic.json"))


def sibling_example(relative: str) -> Any:
    """A JSON file of a sibling package's examples folder, or None when the folder is not beside this package."""
    path = PACKAGES / relative
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
