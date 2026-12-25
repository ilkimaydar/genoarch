"""Helpers shared by the tests: loaders for the shipped synthetic examples and the spec's own expected outputs."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from genoarch_reconcile import CalibrationCertificate, OntologyView, S05Input, S05Resources

HERE = Path(__file__).resolve().parent
EXAMPLES = HERE.parent / "examples"
SPEC = HERE / "fixtures" / "spec"


def load(path: Path) -> dict[str, Any]:
    """A JSON object from a file, `_label` dropped."""
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc.pop("_label", None)
    return doc


def example(name: str) -> dict[str, Any]:
    return load(EXAMPLES / name)


def spec_output(name: str) -> dict[str, Any]:
    return load(SPEC / name)


def ontology() -> OntologyView:
    return OntologyView.from_slice(example("hpo_slice_v2026-09-01.json"))


def certificate(**changes: Any) -> CalibrationCertificate:
    return CalibrationCertificate(**{**example("s05_certificate.synthetic.json"), **changes})


def resources() -> S05Resources:
    return S05Resources(**example("s05_resources.synthetic.json"))


def s05_input(name: str = "s05_answered.input.json", **changes: Any) -> S05Input:
    return S05Input(**{**example(name), **changes})
