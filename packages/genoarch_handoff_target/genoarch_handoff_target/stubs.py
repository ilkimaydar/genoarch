"""NOT_BUILT stub envelopes for S12 and S13 (IFC03 row 94, sketch A18, theme TH30): S15 reads exactly one envelope per stage S01 to S14.

S12 (virtual screening) and S13 (perturbation and simulation screens) have no package. Each stub is a record that says so and nothing else: no ranked
list, no score, no effect size, no label of a screen that did not run. It abstains with the code NOT_BUILT; the status is ABSTAINED by default
(the wording of the IMP52 brief) or SKIPPED (IFC03 row 94 and amendment AM17), chosen in `Settings.stub_status` (DEFAULT_ASSUMED, theme TH30).
A stub is made for S12 and S13 only; any other missing stage is refused.
"""

from __future__ import annotations

from datetime import date
from typing import Sequence

from genoarch_translation.dossier import StageEnvelope

from .errors import refuse
from .settings import Settings
from .to_s15 import stage_envelope
from .vocab import NOT_BUILT_STAGES, S15_STAGES

STUB_VERSION = "NOT_BUILT"
STUB_CODE = "NOT_BUILT"
STUB_DETAIL = "This stage is not built in this release; no screen or simulation was run and none is implied."
# The closed action list of S15 names no action for this; the token is this package's own (UNVERIFIED).
STUB_ACTION = "build_stage"


def not_built_envelope(stage: str, case_date: date, settings: Settings = Settings()) -> StageEnvelope:
    """One stub envelope for S12 or S13."""
    if stage not in NOT_BUILT_STAGES:
        raise refuse("HO_ENVELOPE_MISSING", "the stage given is not one of the two stages without a package (S12, S13)", rows=("IFC03-L094",))
    return stage_envelope(
        stage,
        status=settings.stub_status,
        version=STUB_VERSION,
        case_date=case_date,
        abstentions=[{"code": STUB_CODE, "detail": STUB_DETAIL, "resolves_with": [{"action": STUB_ACTION}]}],
        guarantee="none",
        payload={"stage_not_built": True, "outputs": [], "default_assumed": settings.labels("stub_status")},
    )


def complete_envelopes(envelopes: Sequence[StageEnvelope], case_date: date, settings: Settings = Settings()) -> list[StageEnvelope]:
    """Exactly one envelope per stage S01 to S14, in order: stubs fill S12 and S13 when absent; a real envelope for them is kept.

    Refused when a stage appears twice, when a stage outside S01 to S14 appears, or when a stage other than S12 and S13 is missing.
    """
    by_stage: dict[str, StageEnvelope] = {}
    for envelope in envelopes:
        if envelope.stage in by_stage:
            raise refuse("HO_BAD_SHAPE", f"{envelope.stage} has two envelopes; S15 takes exactly one per stage", rows=("IFC03-L094",))
        by_stage[envelope.stage] = envelope
    for stage in NOT_BUILT_STAGES:
        by_stage.setdefault(stage, not_built_envelope(stage, case_date, settings))
    missing = [stage for stage in S15_STAGES if stage not in by_stage]
    if missing:
        raise refuse(
            "HO_ENVELOPE_MISSING",
            f"no envelope for {', '.join(missing)}; only S12 and S13 are stubbed",
            rows=("IFC03-L094",),
            resolves_with=("run_upstream_step",),
        )
    return [by_stage[stage] for stage in S15_STAGES]
