"""Loaders for the SYNTHETIC S19 reference fixtures.

`tests/fixtures/s19_reference/` holds verbatim copies of four S19 example inputs (plan stage S19, 2026-12-23) and of the IMP06 reference corpus
(`s19_reference_cases.synthetic.json`, 177 SYNTHETIC cases whose `expected` blocks are the S19 reference engine's compact results). Nothing in them is
real patient data; every file carries a SYNTHETIC label.
"""
import copy
import json
from functools import lru_cache
from pathlib import Path
from typing import Any

FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures" / "s19_reference"
CORPUS_PATH = FIXTURE_DIR / "s19_reference_cases.synthetic.json"


@lru_cache(maxsize=None)
def _example(name: str) -> str:
    return (FIXTURE_DIR / f"example_{name}.input.json").read_text(encoding="utf-8")


def example(name: str) -> dict[str, Any]:
    """A fresh copy of one S19 example input (`complete`, `incomplete`, `hold` or `schema_violation`): `{_label, case_spec, case_intake}`."""
    return json.loads(_example(name))


@lru_cache(maxsize=None)
def _corpus() -> str:
    return CORPUS_PATH.read_text(encoding="utf-8")


def corpus() -> dict[str, Any]:
    """A fresh copy of the IMP06 reference corpus."""
    return json.loads(_corpus())


def pair(name: str = "complete") -> dict[str, Any]:
    """A bare `{case_spec, case_intake}` pair from an example, deep-copied so a test may edit it."""
    doc = example(name)
    return {"case_spec": copy.deepcopy(doc["case_spec"]), "case_intake": copy.deepcopy(doc["case_intake"])}


def envelope(name: str = "complete") -> dict[str, Any]:
    """A file shaped as the intake page writes it (IMP06, file version 1.0), around the example `name`."""
    doc = pair(name)
    return {
        "_label": "SYNTHETIC - not real patient data",
        "file_type": "genoarch.case_intake",
        "file_version": "1.0",
        "research_use_only": "Research use only. Genoarch is not a medical device and must not be used for diagnosis, treatment or any clinical decision.",
        "provenance": {"tool": "genoarch-intake-page 0.1.0", "hpo_ontology_version": "SYNTHETIC release", "hpo_annotation_version": "SYNTHETIC release"},
        "case_spec": doc["case_spec"],
        "case_intake": doc["case_intake"],
    }
