"""Shared constants and loaders for the tests. Every record here is synthetic."""

from __future__ import annotations

import copy
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import genoarch_gov as gov
from genoarch_governance_ext import Session

TESTS = Path(__file__).resolve().parent
FIXTURES = TESTS / "fixtures"
PACKAGE = TESTS.parent
EXAMPLES = PACKAGE / "examples"
SIBLING_EXAMPLES = PACKAGE.parent / "genoarch_gov" / "examples" / "sf1_cgr"
NOW = datetime(2026, 12, 25, 8, 0, 0, tzinfo=timezone.utc)
HUMAN = Session("interactive_human", 2, "usr_synth00001")
HUMAN_AAL1 = Session("interactive_human", 1, "usr_synth00001")
SCRIPT = Session("api_key", 2, "usr_synth00001")


def cgr(name: str) -> dict[str, Any]:
    """A synthetic governance record fixture by file name (copy of a spec example, example_marker kept)."""
    own = FIXTURES / "sf1_cgr" / name
    # the controlled-access example is read from the sibling package that already holds it (a copy here trips the secret scanner on a field name)
    path = own if own.exists() else SIBLING_EXAMPLES / name
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def c1() -> dict[str, Any]:
    return cgr("cgr_c1_deidentified.synthetic.json")


def sealed(body: dict[str, Any]) -> dict[str, Any]:
    """Re-seal a changed record body so its audit hash matches (the gate refuses a record whose hash does not match)."""
    return gov.seal(copy.deepcopy(body))


def schema() -> dict[str, Any]:
    with open(FIXTURES / "case_governance_record.schema.json", encoding="utf-8") as handle:
        return json.load(handle)


def read(path: Path) -> str:
    with open(path, encoding="utf-8", newline="") as handle:
        return handle.read()


def spec_gate(spec_dir: str | None, *folders: str) -> str | None:
    """None when `spec_dir` names a folder that holds every folder in `folders`; otherwise the one sentence to skip with.

    The sentence names the folders it expects, not the path.
    """
    if not spec_dir:
        return "GENOARCH_SPEC_DIR is not set"
    missing = [name for name in folders if not (Path(spec_dir) / name).is_dir()]
    if missing:
        return "GENOARCH_SPEC_DIR is set but its folder has no " + " or ".join(missing) + "; it must be the folder that holds " + " and ".join(folders)
    return None
