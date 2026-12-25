"""Owner decisions built under the spec's recommended default (brief item 9 of the R13 wave).

Every decision that the specs leave to the owner (flag OWNER) or to a licence reading (flag LICENCE) is one entry of `DECISIONS`: its id, the question, the
recommended default, the section that gives it, and its flag. The values the code reads sit in one frozen object, `Settings`; `DEFAULTS` holds the spec's
defaults. Every output built from a setting that equals the default carries the label DEFAULT_ASSUMED and the decision id (field `default_assumed`), and a
test per decision shows that another value changes the output.

Nothing here makes a decision for the owner: the defaults are the specs' own recommendations (S11 section 3 and 12, SB10 section 10 "Owner decisions"), and a
choice that no spec recommends is written UNVERIFIED.
"""

from dataclasses import dataclass, replace
from typing import Any, Dict, List, Optional, Tuple

LABEL = "DEFAULT_ASSUMED"


@dataclass(frozen=True)
class Decision:
    """One owner or licence decision: where the spec states it, what the recommended default is and what flag the backlog gives it."""

    decision_id: str
    question: str
    default: str
    source: str
    flag: str  # OWNER, LICENCE or OWNER+LICENCE (the task map of the wave)


DECISIONS: Tuple[Decision, ...] = (
    Decision(
        "S11-D1",
        "share-alike panel (ChEMBL-derived rows) on or off by default",
        "off: lane reads OFF_LICENCE and the empty result is NOT_ASSESSED_LICENCE",
        "S11 sections 2, 3 and 12; SB10 section 4 (OD-017 in SB10 is the same question)",
        "OWNER+LICENCE",
    ),
    Decision(
        "OD-017",
        "ChEMBL-derived rows appear only in S11's share-alike panel",
        "panel off; 12b returns NOT_ASSESSED_LICENCE",
        "SB10 sections 4, 5 and 10 (SB10-D7)",
        "OWNER+LICENCE",
    ),
    Decision(
        "OD-023",
        "hazard rule: held-back compounds are counted, never named",
        "withhold: S11's held-back ids are counted and dropped from the working set",
        "SB10 sections 4 and 8.2 (G03); S11 section 12 calls the same rule O2",
        "OWNER",
    ),
    Decision(
        "OD-016",
        "platform key for the label service (request limits)",
        "no key: the label rung reads supplied label records only; UNVERIFIED (no spec default)",
        "SB10 sections 3, 7 and 10 (SB10-14)",
        "OWNER",
    ),
    Decision(
        "OD-056",
        "sign-off of the safety panel and of the label lexicon audit",
        "unsigned: panel rows and the lexicon audit are labelled unreviewed",
        "SB10 sections 4 and 10 (SB10-13, SB10-15)",
        "OWNER",
    ),
    Decision("SB10-D1", "one engine for 12a and 14a", "(a) one engine, two views, 12a after 14a", "SB10 section 10 Owner decisions", "OWNER"),
    Decision(
        "SB10-D2",
        "second labeller for the gold sets",
        "(a) a person is named before SB10-08; none is named here, so every accuracy gate is labelled unreviewed",
        "SB10 section 10 Owner decisions",
        "OWNER",
    ),
    Decision("SB10-D3", "language-model extraction", "(a) none in v1", "SB10 section 10 Owner decisions", "OWNER"),
    Decision("SB10-D4", "toxicity in 12a", "(a) none; columns dropped in memory", "SB10 section 10 Owner decisions", "OWNER"),
    Decision("SB10-D5", "prediction lane", "(a) ship off; the owner enables it after reading the audit", "SB10 section 10 Owner decisions", "OWNER"),
    Decision(
        "SB10-D6",
        "safety panel for 12b",
        "(b) none at R1; (a) a curated, versioned, reviewed list at R2 with OD-056 sign-off",
        "SB10 section 10 Owner decisions",
        "OWNER+LICENCE",
    ),
    Decision("SB10-D7", "12b parent and release", "(a) R1 as a ChEMBL-only slice behind the share-alike panel", "SB10 section 10 Owner decisions", "OWNER"),
    Decision(
        "SB10-D8", "stages and credits", "(a) fold the three stage names and prices into one A10 amendment (OD-044)", "SB10 section 10 Owner decisions", "OWNER"
    ),
    Decision(
        "SB10-D9",
        "wording review",
        "(a) counsel and a patient-advocate reader review the 11e and 14a strings before R2",
        "SB10 section 10 Owner decisions",
        "OWNER",
    ),
    Decision("SB10-D10", "11e export", "(a) a sidecar table", "SB10 section 10 Owner decisions", "OWNER"),
    Decision("SB10-D11", "DrugCentral ids", "(a) not accepted in v1", "SB10 section 10 Owner decisions", "OWNER+LICENCE"),
)
DECISION_IDS = tuple(d.decision_id for d in DECISIONS)


@dataclass(frozen=True)
class Settings:
    """The values that the owner decisions choose. Every field equals the spec's recommended default unless a caller passes another value."""

    share_alike_panel: bool = False  # S11-D1, OD-017
    hazard_rule: str = "withhold"  # OD-023: "withhold" or "off"
    platform_access: bool = False  # OD-016
    panel_signoff: Optional[str] = None  # OD-056: None means unsigned
    engine_shape: str = "one_engine_two_views"  # SB10-D1
    second_labeller: Optional[str] = None  # SB10-D2: None means no person is named
    language_model_lane: bool = False  # SB10-D3
    toxicity_in_12a: str = "none"  # SB10-D4: only "none" is allowed by the contract (SB10 section 2 has no toxicity field)
    prediction_lane: bool = False  # SB10-D5
    safety_panel: str = "none"  # SB10-D6: "none" at R1, "curated" at R2
    parent_release: str = "r1_chembl_slice"  # SB10-D7
    stage_pricing: str = "single_amendment"  # SB10-D8
    export_form: str = "sidecar"  # SB10-D10: "sidecar" or "phenopacket" (the second is not built)
    drugcentral_ids: str = "not_accepted"  # SB10-D11

    def changed(self) -> List[str]:
        """The setting names whose value differs from the spec default."""
        return [name for name in self.__dataclass_fields__ if getattr(self, name) != getattr(DEFAULTS, name)]

    def with_values(self, **values: Any) -> "Settings":
        """A copy with some values replaced; an unknown name raises."""
        return replace(self, **values)


DEFAULTS = Settings()

# Which decisions each setting stands for (one setting can serve two ids: S11 names the share-alike question D1, SB10 names it OD-017).
SETTING_DECISIONS: Dict[str, Tuple[str, ...]] = {
    "share_alike_panel": ("S11-D1", "OD-017"),
    "hazard_rule": ("OD-023",),
    "platform_access": ("OD-016",),
    "panel_signoff": ("OD-056",),
    "engine_shape": ("SB10-D1",),
    "second_labeller": ("SB10-D2",),
    "language_model_lane": ("SB10-D3",),
    "toxicity_in_12a": ("SB10-D4",),
    "prediction_lane": ("SB10-D5",),
    "safety_panel": ("SB10-D6",),
    "parent_release": ("SB10-D7",),
    "stage_pricing": ("SB10-D8",),
    "export_form": ("SB10-D10",),
    "drugcentral_ids": ("SB10-D11",),
}


# Values of a setting that this package builds. Another value of one of these settings names an alternative that is not built; it is refused, never guessed.
BUILT_VALUES: Dict[str, Tuple[Any, ...]] = {
    "platform_access": (False,),  # OD-016: the label rung reads supplied label records only
    "engine_shape": ("one_engine_two_views",),  # SB10-D1
    "language_model_lane": (False,),  # SB10-D3
    "toxicity_in_12a": ("none",),  # SB10-D4: the contract has no toxicity field
    "parent_release": ("r1_chembl_slice",),  # SB10-D7
    "stage_pricing": ("single_amendment",),  # SB10-D8
    "export_form": ("sidecar",),  # SB10-D10
}


class DecisionNotBuilt(ValueError):
    """A setting names an alternative of an owner decision that this package does not build. The message names the setting and the decision ids only."""

    def __init__(self, setting: str) -> None:
        super().__init__(f"DECISION_NOT_BUILT: {setting} ({', '.join(SETTING_DECISIONS[setting])})")
        self.setting = setting


def require_built(settings: Settings) -> None:
    """Raise `DecisionNotBuilt` when a setting holds a value that is not built (see `BUILT_VALUES`)."""
    for name, allowed in BUILT_VALUES.items():
        if getattr(settings, name) not in allowed:
            raise DecisionNotBuilt(name)


def assumed_ids(settings: Settings, used: Tuple[str, ...]) -> List[str]:
    """The decision ids that an output relied on while the setting still had the spec default, sorted. `used` names the settings the builder read."""
    ids = set()
    for name in used:
        if getattr(settings, name) == getattr(DEFAULTS, name):
            ids.update(SETTING_DECISIONS[name])
    return sorted(ids)


def assumption_rows(settings: Settings, used: Tuple[str, ...]) -> List[Dict[str, str]]:
    """The label rows for the README, the report and the golden file: decision id, label and the default that was assumed."""
    by_id = {d.decision_id: d for d in DECISIONS}
    return [{"decision_id": i, "label": LABEL, "assumed": by_id[i].default} for i in assumed_ids(settings, used)]


def describe() -> List[Dict[str, str]]:
    """Every decision with its default, source and flag (used by the README table and by a test that the table is complete)."""
    return [{"decision_id": d.decision_id, "question": d.question, "default": d.default, "source": d.source, "flag": d.flag, "label": LABEL} for d in DECISIONS]
