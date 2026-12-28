"""Owner decisions built to the spec's recommended default, and the one settings object that holds the choice (R13 brief, item 9).

The specifications leave a few choices to the owner (flag OWNER). The owner has decided none of them. Every output of this package that depends on such a choice
carries a `DefaultLabel` (status `DEFAULT_ASSUMED`, the decision id, the value in force), the choice sits in `ExtSettings`, and a test shows that another value
changes the output. Changing a value here is not an owner decision: it is a switch for a test or for the owner to try.

Decision ids and defaults are read from SL08 ("Owner decisions" and section 4.7 for D50) and SL11 (the OWNER DECISION lines after the backlog).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from ._base import StrictModel

__all__ = [
    "DECISIONS",
    "DEFAULT_ASSUMED",
    "DefaultLabel",
    "ExtSettings",
    "GALLERY_COMPOSITIONS",
    "KIND_C_BACKGROUNDS",
    "NODE_MODES",
    "STORE_PINS",
    "UNVERIFIED",
]

DEFAULT_ASSUMED = "DEFAULT_ASSUMED"
UNVERIFIED = "UNVERIFIED"

GALLERY_COMPOSITIONS = ("A_only", "A_plus_B", "A_plus_B_plus_C")  # SL11 D-SL11-1 options (a), (b), (c)
KIND_C_BACKGROUNDS = (
    "toy_vcf",
    "none",
)  # SL11 D-SL11-4: the spec also lists 1000 Genomes or GIAB samples; those need reuse statements that were not read, so they are not offered
STORE_PINS = ("0.1.27", "0.1.28")  # SL11 D-SL11-7
NODE_MODES = ("prepare_files_only",)  # SL08 4.7 and D50: the platform is not a node; no other mode exists in this package

# decision id -> (spec file, topic, recommended default in the spec's words)
DECISIONS: dict[str, tuple[str, str, str]] = {
    "D-SL08-2": ("SL08", "bearer-link sharing", "off"),
    "D-SL08-3": ("SL08", "self-addressed email digests", "in-app only"),
    "D-SL08-4": ("SL08", "sign-off wording, who locks, single-reader labs", "owner locks; single-reader allowed in one-person workspaces, labelled"),
    "D-SL08-7": ("SL08", "imported panels stay private until their terms are read", "private"),
    "D50": ("SL08", "matchmaking node role (section 4.7)", "the platform is not a node: it prepares a file and the person submits it"),
    "D-SL11-1": ("SL11", "demo-case gallery composition and review", "(a) kind A only, then (b) once a named reviewer signs each case"),
    "D-SL11-4": ("SL11", "background for kind C", "simulated toy VCF"),
    "D-SL11-6": ("SL11", "accessibility claims", "tested against WCAG 2.2 AA on a date with named tools; never the word for legal conformance"),
    "D-SL11-7": ("SL11", "store pin for demo and golden cases", "0.1.27"),
}


class DefaultLabel(StrictModel):
    """The label of an output built under a recommended default: `DEFAULT_ASSUMED`, the decision id and the value in force. `owner_decided` is always False."""

    status: Literal["DEFAULT_ASSUMED"] = DEFAULT_ASSUMED
    decision_id: str
    topic: str
    value: str
    owner_decided: Literal[False] = False

    def line(self) -> str:
        """One line for a report or a README: `DEFAULT_ASSUMED D-SL08-7: topic = value`."""
        return f"{DEFAULT_ASSUMED} {self.decision_id}: {self.topic} = {self.value}"


@dataclass(frozen=True)
class ExtSettings:
    """The choices behind the labels. The defaults are the specs' recommended defaults; none is an owner decision."""

    imported_panels_private_until_terms_read: bool = True  # D-SL08-7
    digests_enabled: bool = False  # D-SL08-3 (off: in-app only)
    link_sharing: bool = False  # D-SL08-2 (off); here it only changes the share notice, the grant logic is the review package's
    single_reader_up_to_members: int = 1  # D-SL08-4: single-reader sign-off only in a workspace with at most this many members (default 1: a one-person lab)
    node_mode: str = "prepare_files_only"  # D50
    gallery_composition: str = "A_only"  # D-SL11-1
    kind_c_background: str = "toy_vcf"  # D-SL11-4
    store_pin: str = "0.1.27"  # D-SL11-7
    overlap_threshold: float = 0.8  # SL11 policy file `resemblance.overlap_check.max_jaccard`: "my pick, untuned" (UNVERIFIED as a requirement)

    def __post_init__(self) -> None:
        if self.node_mode not in NODE_MODES:
            raise ValueError("node_mode is not supported: this package only prepares files (D50)")
        if self.gallery_composition not in GALLERY_COMPOSITIONS:
            raise ValueError("gallery_composition is not one of the three options of D-SL11-1")
        if self.kind_c_background not in KIND_C_BACKGROUNDS:
            raise ValueError("kind_c_background is not one of the supported options of D-SL11-4")
        if self.store_pin not in STORE_PINS:
            raise ValueError("store_pin is not one of the two tags named in D-SL11-7")
        if self.single_reader_up_to_members < 0:
            raise ValueError("single_reader_up_to_members is zero or more")
        if not 0.0 < self.overlap_threshold <= 1.0:
            raise ValueError("overlap_threshold is a Jaccard value above 0 and at most 1")

    def value_of(self, decision_id: str) -> str:
        """The value in force for a decision, as a short token."""
        if decision_id == "D-SL08-2":
            return "link_sharing_on" if self.link_sharing else "off"
        if decision_id == "D-SL08-3":
            return "self_digest_on" if self.digests_enabled else "in_app_only"
        if decision_id == "D-SL08-4":
            return f"owner_locks_single_reader_up_to_{self.single_reader_up_to_members}_members_labelled"
        if decision_id == "D-SL08-7":
            return "private_until_terms_read" if self.imported_panels_private_until_terms_read else "no_hold"
        if decision_id == "D50":
            return self.node_mode
        if decision_id == "D-SL11-1":
            return self.gallery_composition
        if decision_id == "D-SL11-4":
            return self.kind_c_background
        if decision_id == "D-SL11-6":
            return "tested_against_named_tools_no_conformance_word"
        if decision_id == "D-SL11-7":
            return self.store_pin
        raise KeyError(decision_id)

    def label(self, decision_id: str) -> DefaultLabel:
        """The `DEFAULT_ASSUMED` label of one decision, with the value this settings object holds."""
        topic = DECISIONS[decision_id][1]
        return DefaultLabel(decision_id=decision_id, topic=topic, value=self.value_of(decision_id))

    def labels(self, *decision_ids: str) -> tuple[DefaultLabel, ...]:
        """Labels for several decisions, in the order given."""
        return tuple(self.label(d) for d in decision_ids)
