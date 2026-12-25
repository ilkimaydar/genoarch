"""Helpers for the tests: SYNTHETIC cases from `genoarch_intake.synth`, the example form and the reference asset, as models."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from genoarch_annotate import Reference
from genoarch_intake import synth
from genoarch_intake.engine import triage
from genoarch_schema import CaseIntake, CaseSpec, TriageResult

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
FORM_PATH = PACKAGE_ROOT / "examples" / "example_incomplete.synthetic.json"
GOLDEN_PATH = PACKAGE_ROOT / "examples" / "example_incomplete.golden.json"
REFERENCE_PATH = PACKAGE_ROOT / "tests" / "fixtures" / "synthetic_reference.synthetic.json"


def build(*ops: list[Any]) -> tuple[CaseSpec, CaseIntake]:
    """The synthetic base case and intake (they trigger no rule) with the operations applied, as shipped models."""
    case, intake = synth.build_case("test", list(ops)).models()
    assert intake is not None
    return case, intake


def triaged(*ops: list[Any]) -> tuple[CaseSpec, CaseIntake, TriageResult]:
    case, intake = build(*ops)
    return case, intake, triage(case, intake)


def form() -> dict[str, Any]:
    return json.loads(FORM_PATH.read_text(encoding="utf-8"))


def reference() -> Reference:
    return Reference(json.loads(REFERENCE_PATH.read_text(encoding="utf-8")))


def example_models() -> tuple[CaseSpec, CaseIntake, TriageResult]:
    doc = form()
    case, intake = CaseSpec.model_validate(doc["case_spec"]), CaseIntake.model_validate(doc["intake"])
    return case, intake, triage(case, intake)


def held(*ops: list[Any]) -> tuple[CaseSpec, CaseIntake, TriageResult]:
    """A case whose F1 gate is not open: the triage is HOLD."""
    return triaged(["set", "intake.f1_gate", "CLOSED"], *ops)
