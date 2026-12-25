"""Shared helpers for the tests: fixture loading (every fixture here is SYNTHETIC and says so in its `_label` or its name)."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any, Dict

FIXTURES = Path(__file__).resolve().parent / "fixtures"
S08 = FIXTURES / "s08"
SB7 = FIXTURES / "sb7"
ON = date(2026, 12, 23)  # the day the SB7 reference checks use as "today"


def load(directory: Path, name: str) -> Dict[str, Any]:
    return json.loads((directory / name).read_text(encoding="utf-8"))


def load_clean(directory: Path, name: str) -> Dict[str, Any]:
    """A fixture without its `_label` header (the label is not part of any contract)."""
    data = load(directory, name)
    data.pop("_label", None)
    return data


def make_ledger(lg: Dict[str, Any]):
    from genoarch_routing import Ledger

    ledger = Ledger(lg["closed_lists"])
    for row in lg["registry_cases"]:
        ledger.register_case(row["case_ref"], row["case_type"], row["client_label"], row["last_abstain_stage"])
    for entry in lg["ledger"]:
        ledger.add_entry(entry)
    return ledger
