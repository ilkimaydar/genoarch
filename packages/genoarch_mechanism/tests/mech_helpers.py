"""Shared helpers for the genoarch_mechanism tests: paths, a replay run context, case variants. Every case here is SYNTHETIC, not a real person."""

from __future__ import annotations

import copy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from genoarch_connectors import ReplayTransport
from genoarch_connectors.fixtures_io import load_directory
from genoarch_mechanism import CalibrationTables, RunContext, S06Input, load_bundle, run_s06
from genoarch_mechanism.evaluate import AuditTransport
from genoarch_mechanism.models import S06Output
from genoarch_mechanism.reference import load_json

PACKAGE = Path(__file__).resolve().parents[1]
EXAMPLES = PACKAGE / "examples"
FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures"
CLOCK = datetime(2026, 12, 25, 12, 0, 0, tzinfo=timezone.utc)

GENE_D = {"gene": {"symbol": "GENE_D", "hgnc": "SYNTH:D", "ensg": "ENSG_SYNTH_D"}, "prior": 0.2, "variants": []}


def load_case(name: str = "case_scenario1.synthetic.json") -> dict[str, Any]:
    """The case file as a dict (the `_label` header is dropped by the loader)."""
    return copy.deepcopy(load_json(EXAMPLES / name))


def gene_d_case() -> dict[str, Any]:
    """A SYNTHETIC case in the musculoskeletal stratum (n 140) whose only candidate has weak evidence: the implausible path."""
    return {
        "case_id": "SYNTH-002",
        "as_of": "2026-12-23",
        "build": "GRCh38",
        "phenotype": {"present": ["HP:0001252"], "absent": [], "onset": ["HP:0011463"]},
        "operator_profile": "commercial",
        "candidates": [copy.deepcopy(GENE_D)],
    }


def make_ctx(transport: Any = None, **overrides: Any) -> RunContext:
    """A run context on the shipped SYNTHETIC reference bundle, calibration tables and replay fixtures, with a fixed clock."""
    settings: dict[str, Any] = {
        "transport": transport if transport is not None else ReplayTransport.from_directory(EXAMPLES / "fixtures"),
        "clock": lambda: CLOCK,
        "bundle": load_bundle(EXAMPLES / "reference" / "reference.synthetic.json"),
        "tables": CalibrationTables.model_validate(load_json(EXAMPLES / "reference" / "calibration.synthetic.json")),
        "min_null_size": 20,
    }
    settings.update(overrides)
    return RunContext(**settings)


def audit_transport() -> AuditTransport:
    """A replay transport that remembers the hosts it served."""
    return AuditTransport(load_directory(EXAMPLES / "fixtures"))


def run(case: dict[str, Any], **ctx_overrides: Any) -> S06Output:
    """Validate the case dict and run it."""
    return run_s06(S06Input.model_validate(case), make_ctx(**ctx_overrides))


def verdict_of(out: S06Output, gene: str):
    """The verdict entry of one gene."""
    return next(v for v in out.verdicts if v.gene == gene)


def family_of(verdict, name: str):
    """The family entry of one verdict."""
    return next(f for f in verdict.families if f.name == name)
