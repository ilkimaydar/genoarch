"""Wrap an S20 output in the platform's stage envelope (`genoarch_schema.StageResult`): a payload or an abstention, never both, with the input and output
hashes.

The envelope carries the whole step under one stage name, `sv_cnv_analysis` (a pick of this package: S20 §2 names five stages, and the platform's stage
registry does not list them
yet). A run that abstained as a whole (verdict `abstained`) becomes an envelope with the first run-level abstention converted by `genoarch_interop`; any
other run is a payload.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from genoarch_schema import DeterminismClass, StageResult, make_stage_result

from .abstain import to_platform
from .constants import STAGE

ENVELOPE_STAGE = "sv_cnv_analysis"
ENVELOPE_VERSION = "0.1.0"


def to_stage_result(output: Mapping[str, Any], stage_input: Mapping[str, Any]) -> StageResult:
    """The `StageResult` of a finished run. `stage_input` is the plain input dictionary (it is hashed, not stored)."""
    if output["verdict"] == "abstained":
        converted = to_platform(output["abstentions"][0])
        if converted.abstention is None:
            raise ValueError("a licence denial is a denial, not an abstention; the caller reports it as the run's denial")
        return make_stage_result(ENVELOPE_STAGE, ENVELOPE_VERSION, dict(stage_input), DeterminismClass.EXACT, abstention=converted.abstention)
    return make_stage_result(ENVELOPE_STAGE, ENVELOPE_VERSION, dict(stage_input), DeterminismClass.EXACT, payload={"stage": STAGE, **dict(output)})
