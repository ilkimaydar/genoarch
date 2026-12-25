"""Shared helpers for the genoarch_annotate_ext tests. Every fixture is SYNTHETIC."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

PACKAGE_DIR = Path(__file__).resolve().parent.parent
FIXTURES = PACKAGE_DIR / "tests" / "fixtures"
EXAMPLES = PACKAGE_DIR / "examples"
NOTICE = "SYNTHETIC, not a real person"
RUN_UTC = "2026-12-25T00:00:00Z"
NOW = datetime(2026, 12, 25, 0, 0, 0, tzinfo=timezone.utc)


def fixture(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def example(name: str) -> Any:
    return json.loads((EXAMPLES / name).read_text(encoding="utf-8"))


class FakeTime:
    """A monotonic clock and a sleeper that advances it: no test sleeps."""

    def __init__(self) -> None:
        self.t = 0.0
        self.slept: List[float] = []

    def monotonic(self) -> float:
        return self.t

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.t += seconds

    def advance(self, seconds: float) -> None:
        self.t += seconds


def snapshot_copy(snapshots: List[Dict[str, Any]], record_terms: bool = True) -> List[Dict[str, Any]]:
    out = json.loads(json.dumps(snapshots))
    for snap in out:
        if snap["panel_id"] == "SYN-PA-100":
            snap["terms_recorded"] = record_terms
    return out
