"""Shared paths and loaders for the tests. Sibling packages are read by their place in the repository; a missing file skips the test."""

from __future__ import annotations

import copy
import json
from datetime import date
from pathlib import Path
from typing import Any, Dict

import pytest

PKG = Path(__file__).resolve().parents[1]
PACKAGES = PKG.parent
EXAMPLE = PKG / "examples" / "core_ext_case.synthetic.json"
GOLDEN = PKG / "examples" / "golden" / "core_ext_case.summary.golden.json"
BASE_INPUT = PACKAGES / "genoarch_translation" / "examples" / "dossier_input.synthetic.json"
ASOF = date(2026, 12, 23)


def case() -> Dict[str, Any]:
    return json.loads(EXAMPLE.read_text(encoding="utf-8"))


def base_input() -> Dict[str, Any]:
    if not BASE_INPUT.exists():
        pytest.skip("the dossier input example of genoarch_translation is not in this checkout")
    return copy.deepcopy(json.loads(BASE_INPUT.read_text(encoding="utf-8")))


def sibling_json(relative: str) -> Any:
    path = PACKAGES / relative
    if not path.exists():
        pytest.skip(f"{relative} is not in this checkout")
    return json.loads(path.read_text(encoding="utf-8"))
