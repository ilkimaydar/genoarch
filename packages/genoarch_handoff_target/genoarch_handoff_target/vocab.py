"""Closed tables used by several adapters: stage ids, as-of keys, direction words, tiers, taint tokens. Each cites where the words come from."""

from __future__ import annotations

from datetime import date
from typing import Any

# IFC03-A15 / TH02: S-number to A10 stage name (genoarch_schema.A10_STAGE_NAMES). S10 has three A10 stages; the other stages are out of scope here.
STAGE_TO_A10: dict[str, tuple[str, ...]] = {
    "S09": ("target_assessment",),
    "S10": ("structure_resolve", "structure_predict", "pocket_and_ligand"),
    "S11": ("repurposing_hypotheses",),
}

# TH07 option (a): one case date, passed to each stage under that stage's own field name. Kind is the type the receiving model holds.
ASOF_FIELD: dict[str, tuple[str, str]] = {
    "S05": ("knowledge_asof", "date"),
    "S09": ("as_of", "iso_text"),
    "S10": ("knowledge_asof", "date"),
    "S11": ("as_of", "iso_text"),
    "S14": ("as_of", "iso_text"),
    "S18": ("asof", "iso_text"),
    "S15": ("knowledge_asof", "date"),
    "S17": ("knowledge_asof", "iso_text"),
}

# IFC03 rows 33 and 62: S09 safety direction words against the S14 flag words and the S15 SafetyRow words.
S09_TO_S14_APPLIES_TO = {"increase": "increase", "decrease": "decrease", "undetermined": "direction_unknown"}
S09_TO_S15_APPLIES_TO = {"increase": "increase", "decrease": "decrease", "undetermined": "unspecified"}

# IFC03 row 59: S09 tier numbers to the S15 words.
S09_TIER_TO_S15 = {1: "tier_1", 2: "tier_2", 3: "tier_3", None: None}

# IFC03 row 78: S14 status word to the S15 envelope word.
S14_STATUS_TO_S15 = {"COMPLETED": "SUCCEEDED"}

# IFC03 row 82: S18 screen state REFUSED reads as ABSTAINED at the S15 boundary (S18 section 5).
S18_STATE_TO_S15_STATUS = {"REFUSED": "ABSTAINED"}

# IFC03 row 28 / TH08: S10 use-restriction tokens to the vocabulary of genoarch_models (no_docking_feed, no_clinical).
S10_TAINT_TO_MODELS = {"no_docking_screening": "no_docking_feed", "no_healthcare_decisions": "no_clinical"}

# IFC03 row 69 / TH08: S15 RetrievalRow accepts licence classes A, B and C; class D is refused.
S15_RETRIEVAL_CLASSES = ("A", "B", "C")

# S09 section 2: accepted disease id prefixes (MONDO, ORPHA, EFO); SYNTH is the synthetic form of the S09 example schema.
S09_DISEASE_PREFIXES = ("MONDO", "ORPHA", "EFO", "SYNTH")

# S11 section 2 (genoarch_compounds DiseaseRef): MONDO, ORPHA or EFO; S09 also accepts SYNTH, so a synthetic S09 output cannot reach S11 unchanged.
S11_DISEASE_PREFIXES = ("MONDO", "ORPHA", "EFO")

# S09 section 2: the modes of inheritance S09 reads.
S09_MOI = ("AD", "AR", "XLD", "XLR", "MT")

# The two stages without a package. The stubs may be made for these and for no other stage.
NOT_BUILT_STAGES = ("S12", "S13")

# S15 section 2: exactly one envelope per stage S01 to S14.
S15_STAGES = tuple(f"S{n:02d}" for n in range(1, 15))

RUO_NOTICE = "Research use only."


def asof_value(stage: str, day: date) -> Any:
    """The case date in the type and under the field name the stage uses; returns (field name, value)."""
    try:
        field, kind = ASOF_FIELD[stage]
    except KeyError:
        raise KeyError("unknown stage") from None  # a programming error; the raw stage is not repeated
    return field, (day if kind == "date" else day.isoformat())
