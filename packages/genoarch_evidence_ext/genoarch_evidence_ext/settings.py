"""The owner decisions that this package builds under their recommended defaults, and the stamp that says so.

R13 brief item 9: a decision the specification leaves to the owner (flag OWNER) is built under the specification's recommended default, the choice sits
in one named settings object, every output built that way carries the label DEFAULT_ASSUMED with the decision id, and one test per decision shows that
another value changes the output. The owner has decided none of these. A value other than the default is the caller's own statement (label CALLER_SET);
this package cannot check who made it.

Where the specification names an option list (SB4 section 10, owner decisions) the options below are its own; where it names only a question and a default
(S04 section 3.1, O1 and O3) the second option is this build's reading of the question and is marked so in `Decision.note`.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, Mapping, Optional, Tuple

DEFAULT_ASSUMED = "DEFAULT_ASSUMED"
CALLER_SET = "CALLER_SET"


class SettingRefused(ValueError):
    """A setting value outside the closed list of its decision. The message names the decision id, never the value."""


@dataclass(frozen=True)
class Decision:
    """One owner decision: its id, where it comes from, the closed list of values and the recommended default."""

    decision_id: str
    spec: str
    topic: str
    default: str
    options: Tuple[str, ...]
    source: str
    note: str = ""
    owner_status: str = "OWNER_HAS_NOT_DECIDED"


DECISIONS: Mapping[str, Decision] = {
    "S04:O1": Decision(
        "S04:O1",
        "S04",
        "whether charging credits, or persisting values derived from a class D predictor, makes a run commercial",
        "no_credits_on_academic_nc",
        ("no_credits_on_academic_nc", "no_persisted_class_d_points"),
        "S04 section 3.1 (O1) and section 9",
        "the default is the one the specification states; the second value is this build's reading of the other half of the question "
        "(UNVERIFIED as an owner option)",
    ),
    "S04:O3": Decision(
        "S04:O3",
        "S04",
        "the gnomAD licence conflict (a share-alike database licence against 'without restriction' and CC0)",
        "C",
        ("C", "A"),
        "S04 section 3.2 (class C until O3)",
        "the second value is the reading 'no restriction'; which reading holds is the owner's",
    ),
    "S04:WORDING_REVIEW": Decision(
        "S04:WORDING_REVIEW",
        "S04",
        "wording review of the abstention texts, forms and conflict messages (backlog S4-12)",
        "pending_owner_review",
        ("pending_owner_review", "reviewed_by_owner"),
        "S04 section 10, task S4-12 (flag: wording review)",
        "the specification names the review but gives it no decision id; this id is proposed here (UNVERIFIED)",
    ),
    "SB4:D2": Decision(
        "SB4:D2",
        "SB4",
        "licence gating of restricted splice sources",
        "both_enums",
        ("both_enums", "merged_enum"),
        "SB4 section 10, owner decision SB4-D2",
        "(a) admit a restricted source only when S04 licence_mode and S06 operator_profile both allow it; (b) one merged enum (RT01-023)",
    ),
    "SB4:D4": Decision(
        "SB4:D4",
        "SB4",
        "reading path of the 4e mechanism and inheritance source",
        "pinned_g2p_panel_files",
        ("pinned_g2p_panel_files", "open_targets_rows"),
        "SB4 section 10, owner decision SB4-D4",
        "(a) platform-pinned G2P panel files once a person reads G2P's terms; (b) Open Targets rows meanwhile",
    ),
    "SB4:D5": Decision(
        "SB4:D5",
        "SB4",
        "source of the phenotype-match level for PS2 and PM6",
        "person_states_level",
        ("person_states_level", "band_s05_score"),
        "SB4 section 10, owner decision SB4-D5",
        "(a) a person states it per case; (b) band S05's phenotype score (uncalibrated)",
    ),
    "SB4:D6": Decision(
        "SB4:D6",
        "SB4",
        "reviewer policy of the curation workspace",
        "single_default_two_person_selectable",
        ("single_default_two_person_selectable", "two_person_always"),
        "SB4 section 10, owner decision SB4-D6",
        "(a) `single`, labelled, with `two_person` selectable per workspace; (b) `two_person` always",
    ),
    "SB4:D7": Decision(
        "SB4:D7",
        "SB4",
        "whether a reviewer may raise the strength of a draft",
        "lower_only",
        ("lower_only", "raise_within_ruleset_max"),
        "SB4 section 10, owner decision SB4-D7",
        "(a) reviewers may lower but not raise; raising needs a new cited item; (b) raise within the ruleset maximum with a reason "
        "(not built: needs a change in genoarch_curation)",
    ),
    "SB4:D8": Decision(
        "SB4:D8",
        "SB4",
        "which exports leave the curation workspace",
        "va_spec_sidecar_only",
        ("va_spec_sidecar_only", "sidecar_and_export_stubs"),
        "SB4 section 10, owner decision SB4-D8",
        "(a) a VA-Spec-shaped sidecar only; seqr and Scout after a person reads their formats and duties; (b) both now",
    ),
}


ATTRIBUTE_OF: Mapping[str, str] = {
    "S04:O1": "o1",
    "S04:O3": "o3",
    "S04:WORDING_REVIEW": "wording_review",
    "SB4:D2": "d2",
    "SB4:D4": "d4",
    "SB4:D5": "d5",
    "SB4:D6": "d6",
    "SB4:D7": "d7",
    "SB4:D8": "d8",
}


@dataclass(frozen=True)
class ExtSettings:
    """The one settings object of the package: one value per decision, each a member of the closed list of its decision. Defaults are the recommended ones."""

    o1: str = DECISIONS["S04:O1"].default
    o3: str = DECISIONS["S04:O3"].default
    wording_review: str = DECISIONS["S04:WORDING_REVIEW"].default
    d2: str = DECISIONS["SB4:D2"].default
    d4: str = DECISIONS["SB4:D4"].default
    d5: str = DECISIONS["SB4:D5"].default
    d6: str = DECISIONS["SB4:D6"].default
    d7: str = DECISIONS["SB4:D7"].default
    d8: str = DECISIONS["SB4:D8"].default

    def __post_init__(self) -> None:
        for decision_id, attribute in ATTRIBUTE_OF.items():
            if getattr(self, attribute) not in DECISIONS[decision_id].options:
                raise SettingRefused(f"{decision_id}: value is not in the closed list")

    def value(self, decision_id: str) -> str:
        """The chosen value of one decision."""
        if decision_id not in ATTRIBUTE_OF:
            raise SettingRefused("unknown decision id")
        return getattr(self, ATTRIBUTE_OF[decision_id])

    def label(self, decision_id: str) -> str:
        """DEFAULT_ASSUMED while the value is the recommended default, CALLER_SET otherwise."""
        return DEFAULT_ASSUMED if self.value(decision_id) == DECISIONS[decision_id].default else CALLER_SET

    def stamp(self, decision_id: str) -> dict[str, Any]:
        """`{decision_id, label, value, owner_status}`: the stamp that every output built under a decision carries."""
        return {
            "decision_id": decision_id,
            "label": self.label(decision_id),
            "value": self.value(decision_id),
            "owner_status": DECISIONS[decision_id].owner_status,
        }

    def stamps(self, *decision_ids: str) -> list[dict[str, Any]]:
        """Stamps of several decisions, in the order given."""
        return [self.stamp(d) for d in decision_ids]

    def with_value(self, decision_id: str, value: str) -> "ExtSettings":
        """A copy with one decision changed (a caller's statement, label CALLER_SET). A value outside the closed list is refused."""
        if decision_id not in ATTRIBUTE_OF:
            raise SettingRefused("unknown decision id")
        return replace(self, **{ATTRIBUTE_OF[decision_id]: value})


DEFAULT_SETTINGS = ExtSettings()


def stamp_output(output: Mapping[str, Any], settings: ExtSettings, *decision_ids: str, notice: Optional[str] = None) -> dict[str, Any]:
    """A copy of an output dict with the decision stamps (and the notice, when given) added under `decisions` and `notice`."""
    out = dict(output)
    out["decisions"] = settings.stamps(*decision_ids)
    if notice is not None:
        out["notice"] = notice
    return out
