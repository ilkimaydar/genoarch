"""Command line for the worked example: one case file in, the result and its two exports out as JSON.

    python -m genoarch_phenotyping_ext CASE.json --index INDEX.json.gz --registry REGISTRY.json --calibration GATE.json [--accept HP:0000365]

`CASE.json` is an S01 input with a top-level `synthetic_notice` (the notice is checked and removed). The engine's own calibration file is read from the
index's folder when it holds `calibration.json`. Nothing is read from the network; the output is the same bytes for the same inputs.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path
from typing import Any, Optional, Sequence

from genoarch_core.engine import Engine
from genoarch_core.index_io import read_index
from genoarch_phenotyping import Gate, GateCalibration, LexicalProposer, Normaliser

from .export import export_selection
from .models import S01Input
from .provenance import ReleaseInfo, file_sha256
from .step1 import run_step1

SYNTHETIC_NOTICE = "SYNTHETIC, not a real person"


def load_synthetic(path: Path) -> dict[str, Any]:
    """Read a JSON example, require the exact `synthetic_notice`, and return the document without it."""
    doc = json.loads(path.read_text(encoding="utf-8"))
    if doc.get("synthetic_notice") != SYNTHETIC_NOTICE:
        raise ValueError("an example file must carry the field synthetic_notice with the exact text")
    return {k: v for k, v in doc.items() if k != "synthetic_notice"}


def load_registry(path: Path) -> list[ReleaseInfo]:
    """Release rows (`tag`, `published`) of a synthetic registry file."""
    doc = load_synthetic(path)
    return [ReleaseInfo(row["tag"], date.fromisoformat(row["published"])) for row in doc["releases"]]


def run_example(
    case_path: Path, index_path: Path, registry_path: Optional[Path], calibration_path: Optional[Path], accepted: Sequence[str] = (),
) -> dict[str, Any]:
    """The JSON document the command prints: the S01 output and the L1 and L4 exports."""
    engine_cal_path = index_path.parent / "calibration.json"
    engine = Engine(read_index(index_path), json.loads(engine_cal_path.read_text()) if engine_cal_path.exists() else {})
    calibration = None
    if calibration_path is not None:
        calibration = GateCalibration.from_dict({k: v for k, v in json.loads(calibration_path.read_text()).items() if k != "synthetic_notice"})
    run = run_step1(
        S01Input.model_validate(load_synthetic(case_path)), engine=engine, proposer=LexicalProposer.from_kb(engine.kb), normaliser=Normaliser(engine),
        gate=Gate(calibration), index_sha256=file_sha256(index_path), registry=load_registry(registry_path) if registry_path else None, accepted=accepted,
    )
    export = export_selection(run)
    return {
        "synthetic_notice": SYNTHETIC_NOTICE,
        "output": run.output.to_dict(),
        "export": {"l1_row": export.l1_row, "l4_items": [item.model_dump(mode="json") for item in export.l4_items]},
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="genoarch_phenotyping_ext", description="Run the Step 1 worked example (research use only).")
    parser.add_argument("case", type=Path)
    parser.add_argument("--index", type=Path, required=True)
    parser.add_argument("--registry", type=Path)
    parser.add_argument("--calibration", type=Path)
    parser.add_argument("--accept", action="append", default=[], help="HPO id of a held term that a reviewer accepted (repeatable)")
    args = parser.parse_args(argv)
    result = run_example(args.case, args.index, args.registry, args.calibration, args.accept)
    sys.stdout.write(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
