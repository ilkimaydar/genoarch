"""Stage catalogue for cohort admission: which stages a manifest may name, what each is held at, which are never or conditionally batchable.

SX2 section 2: ``stages[]`` carries A10 stage names; S12 and S13 are never batched and S11 only after V04 SG-4. SX2 section 3 says S12's stage names
are A10's and that S13's registry names were not read (UNVERIFIED). The real registry is the owner's platform data; this module takes a catalogue as an
argument. ``SYNTHETIC_CATALOGUE`` holds the eight stage names and credit holds of the SX2 reference model (``sx2_checks.py``, 59 credits a case, the
SL06 worked example) and two S12 names; every name and number in it is a synthetic stand-in, not the platform's registry.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, Iterable, Optional, Tuple

STAGE_NAME = re.compile(r"[a-z_]{3,40}")  # the reference model's shape check for a stage name in a manifest
NEVER_BATCHED_STEPS = ("S12", "S13")  # SX2 section 2 and section 5 (COHORT_STAGE_NOT_BATCHABLE)
GATED_STEPS = ("S11",)  # batch only after V04 SG-4 passes (SX2 section 2)


class UnknownStage(KeyError):
    """A stage name that the catalogue does not hold."""


@dataclass(frozen=True)
class StageInfo:
    """One stage: its name, the credits a case is held at for it, and the step it belongs to when that matters for batching."""

    name: str
    credits: int
    step: Optional[str] = None


class StageCatalogue:
    """An immutable name -> StageInfo map with a source label that says whether the contents are synthetic."""

    def __init__(self, stages: Iterable[StageInfo], *, source: str) -> None:
        self._stages: Dict[str, StageInfo] = {}
        for info in stages:
            if not STAGE_NAME.fullmatch(info.name) or isinstance(info.credits, bool) or not isinstance(info.credits, int) or info.credits < 0:
                raise ValueError(f"bad catalogue row for {info.name!r}")
            if info.name in self._stages:
                raise ValueError(f"duplicate stage {info.name!r}")
            self._stages[info.name] = info
        self.source = source

    def __contains__(self, name: object) -> bool:
        return name in self._stages

    def get(self, name: str) -> StageInfo:
        """The row for ``name``; raises UnknownStage."""
        try:
            return self._stages[name]
        except KeyError:
            raise UnknownStage(name) from None

    def names(self) -> Tuple[str, ...]:
        """Stage names in a fixed order (insertion order)."""
        return tuple(self._stages)

    def hold_per_case(self, stages: Iterable[str]) -> int:
        """The credits one case is held at for these stages (the sum of the stage holds)."""
        return sum(self.get(name).credits for name in stages)

    def batchable(self, name: str, *, sg4_passed: bool) -> bool:
        """False for an S12 or S13 stage always, and for an S11 stage until SG-4 has passed (SX2 section 2)."""
        step = self.get(name).step
        if step in NEVER_BATCHED_STEPS:
            return False
        if step in GATED_STEPS and not sg4_passed:
            return False
        return True


SYNTHETIC_CATALOGUE = StageCatalogue(
    [
        StageInfo("phenotype_rank", 0),
        StageInfo("variant_consequence", 3),
        StageInfo("variant_frequency", 3),
        StageInfo("clinical_assertion", 3),
        StageInfo("expression_evidence", 10),
        StageInfo("mechanism_context", 10),
        StageInfo("target_assessment", 10),
        StageInfo("structure_resolve", 5),
        StageInfo("repurposing_hypotheses", 15, step="S11"),
        StageInfo("screen_ligand", 0, step="S12"),
        StageInfo("screen_structure", 0, step="S12"),
    ],
    source="SYNTHETIC stand-in (SX2 reference model names and credits); not the platform stage registry",
)
EIGHT_STAGES = (
    "variant_consequence", "variant_frequency", "clinical_assertion", "expression_evidence",
    "mechanism_context", "target_assessment", "structure_resolve", "repurposing_hypotheses",
)  # the eight-stage cohort of the SX2 worked example: 59 credits a case
