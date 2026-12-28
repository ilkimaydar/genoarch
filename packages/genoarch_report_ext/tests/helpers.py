"""Shared helpers of the tests: fixture loaders (SYNTHETIC files copied into tests/fixtures/)."""

from __future__ import annotations

import copy
import json
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def load(name: str):
    """A deep copy of a fixture, so a test may change it."""
    return copy.deepcopy(json.loads((FIXTURES / name).read_text(encoding="utf-8")))


def s16_request():
    return load("s16_worked_request.synthetic.json")


def s17_report():
    return load("s17_report.synthetic.json")


def optin(report, **over):
    base = {
        "actor_type": "human_session",
        "scope": "phenopacket_fragment_export",
        "investigator_ref": "acct-synth-01",
        "report_content_digest": report["header"]["content_sha256"],
        "decided_at": "2026-12-25T10:00:00Z",
    }
    base.update(over)
    return base
