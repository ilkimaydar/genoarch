"""INT09: the output of the real S09 package (IMP39) is read by the S11 package's view of it (IMP44), hand-off Step 9 to Step 11 (VER16-08).

IMP44 wrote `S09Output` as a view of the fields S11 reads because no S09 package existed; its fields forbade every other key, so the real output was refused
with 18 errors. The view now ignores the parts S11 does not read and keeps its own rules for the parts it does. All data is SYNTHETIC (the IMP39 golden
output); nothing here touches the network. Research use only.
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PACKAGES = ROOT / "packages"
for _name in ("genoarch_compounds", "genoarch_schema", "genoarch_connectors", "genoarch_gov", "genoarch_interop", "genoarch_prov", "genoarch_resources",
              "genoarch_privacy", "genoarch_dag"):
    _path = str(PACKAGES / _name)
    if _path not in sys.path:
        sys.path.append(_path)
if str(ROOT / "core") not in sys.path:
    sys.path.append(str(ROOT / "core"))

from genoarch_compounds import S09Output  # noqa: E402
from pydantic import ValidationError  # noqa: E402

GOLDEN = PACKAGES / "genoarch_target" / "examples" / "golden_output.json"


@pytest.fixture()
def real_s09() -> dict:
    return copy.deepcopy(json.loads(GOLDEN.read_text(encoding="utf-8"))[0])


def test_the_real_s09_output_is_read_by_the_s11_view_and_the_parts_s11_reads_come_through(real_s09):
    view = S09Output.model_validate(real_s09)
    assert view.decision == real_s09["decision"]
    assert view.direction == real_s09["direction"]
    assert view.handoff.s11.mode == real_s09["handoff"]["s11"]["mode"]
    assert list(view.handoff.s11.blocked_rows) == real_s09["handoff"]["s11"]["blocked_rows"]


def test_the_s11_view_still_applies_its_own_rules_to_the_real_object(real_s09):
    S09Output.model_validate(real_s09)  # the unchanged object is accepted, so each refusal below is for the edit and not for the extra parts
    wrong_direction = copy.deepcopy(real_s09)
    wrong_direction["handoff"]["s11"]["direction"] = "decrease" if real_s09["direction"] != "decrease" else "increase"
    with pytest.raises(ValidationError):
        S09Output.model_validate(wrong_direction)
    unknown_word = copy.deepcopy(real_s09)
    unknown_word["decision"] = "maybe"
    with pytest.raises(ValidationError):
        S09Output.model_validate(unknown_word)
    missing = copy.deepcopy(real_s09)
    del missing["handoff"]
    with pytest.raises(ValidationError):
        S09Output.model_validate(missing)
