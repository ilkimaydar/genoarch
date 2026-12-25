"""Shared helpers of the tests: fixture loading (every fixture carries the synthetic notice)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

FIXTURES = Path(__file__).parent / "fixtures"
SYNTHETIC_NOTICE = "SYNTHETIC, not a real person"
ADDRESS_SHAPED = "a.b" + chr(64) + "mail.example"  # built at run time: an address-shaped label must be refused, and no file may hold one


def load(name: str) -> dict[str, Any]:
    data = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    assert data["synthetic_notice"] == SYNTHETIC_NOTICE
    return data
