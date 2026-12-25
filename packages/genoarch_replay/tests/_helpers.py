"""Shared helpers for the genoarch_replay tests. Everything is SYNTHETIC."""
from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, List

from genoarch_replay.catalogue import SYNTHETIC_CATALOGUE
from genoarch_replay.synthetic import SYNTHETIC_LABEL

FIXTURES = Path(__file__).resolve().parent / "fixtures"
GOLDEN = Path(__file__).resolve().parent / "golden"
LABELS = ("CL-01", "CL-02")
catalogue = SYNTHETIC_CATALOGUE


def load_json(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def read_csv_rows(name: str) -> List[dict]:
    lines = [ln for ln in (FIXTURES / name).read_text(encoding="utf-8").splitlines() if ln and not ln.startswith("#")]
    return list(csv.DictReader(lines))


def header_lines(name: str) -> List[str]:
    return [ln for ln in (FIXTURES / name).read_text(encoding="utf-8").splitlines() if ln.startswith("#")]


__all__ = ["FIXTURES", "GOLDEN", "LABELS", "SYNTHETIC_LABEL", "catalogue", "header_lines", "load_json", "read_csv_rows"]


# ----- F6c builders shared by the seal, replay and diff tests -----

def sealed_run(*, key=None, input_class="synthetic", pins=None, registry=None):
    """A synthetic run, its sealed record, and a register that issued the record on 2026-12-01. Returns (run, sealed, register)."""
    from genoarch_replay import SealRegister, seal_record
    from genoarch_replay.synthetic import run_synthetic

    run = run_synthetic(key=key, pins=pins, registry=registry)
    sealed = seal_record(run.record, input_class=input_class)
    register = SealRegister()
    register.register(sealed["seal"]["record_hash"], "2026-12-01")
    return run, sealed, register


def resealed(sealed, mutate):
    """A copy of ``sealed`` changed by ``mutate`` and then sealed again with every hash recomputed (what a forger does)."""
    import copy

    from genoarch_replay import seal_record

    clone = copy.deepcopy(sealed)
    clone.pop("seal")
    mutate(clone)
    return seal_record(clone, input_class=clone["request"]["input_class"])


def stage_of(record, name):
    return next(s for s in record["stage_runs"] if s["stage"] == name)
