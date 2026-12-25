"""Shared paths and builders for the tests. SYNTHETIC data only."""

from __future__ import annotations

import json
from datetime import date, datetime, timezone
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1]
EXAMPLES = PACKAGE / "examples"
CASE = EXAMPLES / "case_ext.synthetic.json"
GOLDEN = EXAMPLES / "golden_ext.synthetic.json"
SIBLINGS = (
    "genoarch_schema",
    "genoarch_prov",
    "genoarch_resources",
    "genoarch_connectors",
    "genoarch_interop",
    "genoarch_qa",
    "genoarch_mechanism",
    "genoarch_omics",
)
NOW = datetime(2026, 12, 25, 12, 0, 0, tzinfo=timezone.utc)
AS_OF = date(2026, 12, 23)


def case() -> dict:
    return json.loads(CASE.read_text(encoding="utf-8"))


def clock():
    return NOW
