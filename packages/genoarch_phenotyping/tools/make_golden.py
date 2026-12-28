"""Write the golden files of `tests/golden/` from the code of this package.

    python tools/make_golden.py [INDEX]

INDEX defaults to web/data/index.json.gz of the checkout. Review the diff before committing: a change in a golden file is a change in behaviour.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent.parent
ROOT = PACKAGE.parents[1]
for entry in reversed((PACKAGE / "tests", PACKAGE, ROOT / "core", ROOT / "packages" / "genoarch_schema")):
    sys.path.insert(0, str(entry))

from genoarch_core.engine import Engine  # noqa: E402
from genoarch_core.index_io import read_index  # noqa: E402
from genoarch_phenotyping import GateCalibration, LexicalProposer, Normaliser  # noqa: E402
from phen_golden import CASES, GOLDEN_DIR, calibration_text, golden_text, run_case  # noqa: E402


def main(argv: list[str]) -> int:
    index = Path(argv[0]) if argv else ROOT / "web" / "data" / "index.json.gz"
    engine = Engine(read_index(index), {})
    proposer, normaliser = LexicalProposer.from_kb(engine.kb), Normaliser(engine)
    GOLDEN_DIR.mkdir(exist_ok=True)
    (GOLDEN_DIR / "synthetic_calibration.json").write_text(calibration_text(), encoding="utf-8")
    calibration = GateCalibration.from_dict(json.loads(calibration_text()))
    for name, case in CASES.items():
        text = golden_text(name, run_case(case, proposer, normaliser, engine, calibration), proposer.lexicon.fingerprint())
        (GOLDEN_DIR / f"{name}.json").write_text(text, encoding="utf-8")
        print("wrote", name)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
