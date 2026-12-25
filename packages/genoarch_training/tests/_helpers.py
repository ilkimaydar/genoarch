"""Shared helpers for the tests: paths, a SYNTHETIC toy profile source and small builders. Everything here is invented; no real person or case."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from genoarch_training.generator import DiseaseProfile, PolicyError, ProfileTerm

PACKAGE_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = PACKAGE_DIR.parents[1]
EXAMPLES = PACKAGE_DIR / "examples"
DEMO_DIR = PACKAGE_DIR / "genoarch_training" / "demo_cases"
INDEX_FILE = REPO_ROOT / "web" / "data" / "index.json.gz"
CALIBRATION_FILE = REPO_ROOT / "web" / "data" / "calibration.json"
RELIABILITY_FILE = REPO_ROOT / "web" / "data" / "eval_reliability.json"


def load(path: Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def copy_gallery(tmp_path: Path) -> Path:
    """A writable copy of the shipped demo-case folder."""
    target = tmp_path / "demo_cases"
    shutil.copytree(DEMO_DIR, target)
    return target


def toy_terms(start: int, count: int, high_from: int) -> tuple[ProfileTerm, ...]:
    """Invented terms with plainly fake ids (HP:99xxxxx is outside the real range). Terms from `high_from` on are frequent (0.9); every fifth is rare (0.1)."""
    terms = []
    for i in range(count):
        freq = 0.9 if i >= high_from else (0.1 if i % 5 == 0 else (None if i % 7 == 0 else 0.5))
        terms.append(ProfileTerm(f"HP:99{start + i:05d}", f"SYNTHETIC term {start + i}", freq))
    return tuple(terms)


class ToySource:
    """A SYNTHETIC profile source: three large invented ORPHA profiles, one invented OMIM profile and one small ORPHA profile."""

    meta = {"ontology_version": "SYNTHETIC-1", "annotation_header": {"version": "SYNTHETIC-1"}, "inputs": {"phenotype.hpoa": {"sha256": "0" * 64}}}

    def __init__(self) -> None:
        self._profiles = {
            "ORPHA:SYN-A": DiseaseProfile("ORPHA:SYN-A", "SYNTHETIC disease A", toy_terms(1, 40, 30)),
            "ORPHA:SYN-B": DiseaseProfile("ORPHA:SYN-B", "SYNTHETIC disease B", toy_terms(1001, 40, 20)),
            "ORPHA:SYN-C": DiseaseProfile("ORPHA:SYN-C", "SYNTHETIC disease C", toy_terms(2001, 40, 20)),
            "OMIM:SYN-D": DiseaseProfile("OMIM:SYN-D", "SYNTHETIC disease D", toy_terms(3001, 40, 20)),
            "ORPHA:SYN-E": DiseaseProfile("ORPHA:SYN-E", "SYNTHETIC disease E", toy_terms(4001, 7, 3)),
        }

    def disease_ids(self) -> list[str]:
        return list(self._profiles)

    def profile(self, disease_id: str) -> DiseaseProfile:
        try:
            return self._profiles[disease_id]
        except KeyError as exc:
            raise PolicyError(f"unknown disease id {disease_id}") from exc
