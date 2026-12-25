"""Shared test helpers: loaders for the SYNTHETIC example files and small builders. Nothing here reads the network or the clock."""

import copy
import json
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from genoarch_compounds import LaneInputs, S11Input, run_s11
from genoarch_compounds.treatment_reports import ReportsInput, build_reading_list

PACKAGE_DIR = Path(__file__).resolve().parent.parent
EXAMPLES = PACKAGE_DIR / "examples"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
GOLDEN = Path(__file__).resolve().parent / "golden"
GENE = "ENSG_SYN_X"


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def s11_doc() -> dict:
    return copy.deepcopy(load_json(EXAMPLES / "s11_case.synthetic.json"))


def run_doc(doc: dict, **kwargs: Any):
    """Validate and run one S11 example document; returns the list of outputs."""
    inp = S11Input.model_validate(doc["input"])
    lanes = {key: LaneInputs.model_validate(value) for key, value in doc["lane_inputs"].items()}
    return run_s11(inp, lanes, **kwargs)


def run_one(modify: Optional[Callable[[dict], None]] = None, **kwargs: Any):
    """The example with an optional edit applied to the document first; returns the single output."""
    doc = s11_doc()
    if modify:
        modify(doc)
    return run_doc(doc, **kwargs)[0]


def rows_of(doc: dict) -> list:
    return doc["lane_inputs"][GENE]["activity_rows"]


def keep_rows(doc: dict, compounds: set) -> None:
    doc["lane_inputs"][GENE]["activity_rows"] = [r for r in rows_of(doc) if r["compound"] in compounds]


def reports_doc() -> dict:
    return copy.deepcopy(load_json(EXAMPLES / "reports_11e.synthetic.json"))


def reading_list(modify: Optional[Callable[[dict], None]] = None) -> dict:
    doc = reports_doc()
    inp: Dict[str, Any] = doc["input"]
    if modify:
        modify(inp)
    return build_reading_list(ReportsInput.model_validate(inp))
