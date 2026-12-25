"""One settings object for every choice the specs leave to the owner (flag OWNER) or to a licence reading (flag LICENCE).

The R13 brief (item 9) lets this package build such tasks under the spec's recommended default, with every output, README row and report row labelled
`DEFAULT_ASSUMED` and the decision id. The ids below are the rows of the Decisions Needed table (D26, D29, D31, D166 to D175) that the spec's own decision
names map to (SB1-D1 is D166 and so on). A decision that S02 never numbers is tied to the nearest table row and says so. Nothing here is an owner
decision: a default is a place-holder that a person replaces by passing another `Assumptions`.

A value that stands for a recorded human act (a licence read, a legal review) defaults to `None`: this package never records such an act for anyone.
"""

from __future__ import annotations

from dataclasses import dataclass, fields
from typing import Optional

DEFAULT_ASSUMED = "DEFAULT_ASSUMED"
SYNTHETIC_NOTICE = "SYNTHETIC, not a real person"
NOTICE = "Research use only. Technical triage of variant-file evidence; it says nothing about a person's health."
NOTHING_SENT = "Nothing was sent off your device."


@dataclass(frozen=True)
class DecisionInfo:
    """Where a decision comes from and what the default is, in words taken from the spec and the Decisions Needed table."""

    decision_id: str
    spec_name: str
    task_ids: tuple[str, ...]
    default_text: str


DECISIONS: dict[str, DecisionInfo] = {
    "D26": DecisionInfo(
        "D26",
        "S02 section 3, 7 and 12 (UCSC chain terms)",
        ("S02/T-07",),
        "ship the chains in the non-commercial profile, otherwise disable liftover (GRCh37 passes through with a notice)",
    ),
    "D31": DecisionInfo("D31", "S02 section 4.1 and T-13 (sealed export, OWNER legal)", ("S02/T-13",), "build after the T-16 legal review"),
    "D29": DecisionInfo(
        "D29", "S02 section 4.1 and T-15 (local companion, OWNER scope)", ("S02/T-15",), "large WGS or gVCF go to the companion; build after the first release"
    ),
    "D30": DecisionInfo(
        "D30",
        "S02 section 3 and T-04 (1000G and GIAB reuse; the spec names no id for T-04, this is the nearest row)",
        ("S02/T-04",),
        "derived assets are redistributed only if the reuse statement allows; none is read here",
    ),
    "D25": DecisionInfo(
        "D25", "S02 section 3 (gnomAD terms)", ("S02/T-04",), "gnomAD is not a panel source; class C and API-only until the policies page is read"
    ),
    "D166": DecisionInfo("D166", "SB1-D1 ledger home at R1", ("SB1-09", "SB1-10"), "thin ledger in 2b; S19 supersedes it by test_id"),
    "D167": DecisionInfo("D167", "SB1-D2 missing pipeline metadata", ("SB1-01",), "scoped cap: tier B at most and de novo limited"),
    "D169": DecisionInfo("D169", "SB1-D4 exon tables for GRCh37 and CHM13", ("SB1-09", "SB1-10", "SB1-11"), "GRCh38 only at R1"),
    "D170": DecisionInfo("D170", "SB1-D5 registry scope", ("SB1-06",), "at most 10 open-licence entries, links only"),
    "D172": DecisionInfo("D172", "SB1-D7 prior-report input", ("SB1-09",), "coded entry only"),
    "D173": DecisionInfo("D173", "SB1-D8 capture-design BEDs", ("SB1-09",), "user-supplied at R1; a vendor registry only after a licence read"),
    "D174": DecisionInfo("D174", "SB1-D9 release split", ("SB1-11", "SB1-15"), "2a and 2b at R1, 2c at R2"),
    "D175": DecisionInfo("D175", "SB1-D10 transcript basis", ("SB1-11",), "MANE Select only; the optional second MANE set is not read by default"),
}


def label(decision_id: str) -> str:
    """The label every default-built output carries, for example `DEFAULT_ASSUMED:D26`."""
    if decision_id not in DECISIONS:
        raise KeyError(f"unknown decision id {decision_id!r}")
    return f"{DEFAULT_ASSUMED}:{decision_id}"


@dataclass(frozen=True)
class Assumptions:
    """Every default in one place. Pass another instance to change an output; `labels()` names the decision behind each field."""

    # D26 (S02 section 3, 7): chains only in the non-commercial profile; a UCSC-origin chain also needs a recorded licence read (None: none recorded)
    operator_profile: str = "academic_nc"
    chain_licence_record: Optional[str] = None
    # D31 (S02 T-13): sealed export waits for the T-16 legal review; None: no review recorded, so nothing is sealed
    legal_review_record: Optional[str] = None
    # D29 (S02 section 4.1, T-15): the assays and formats routed to the companion
    companion_assays: tuple[str, ...] = ("WGS", "GVCF")
    # D166 (SB1-D1): the thin ledger lives in 2b
    ledger_home: str = "thin_ledger_in_2b"
    # D167 (SB1-D2): scoped cap
    missing_pipeline: str = "scoped_cap"
    # D169 (SB1-D4): builds that may use the pinned exon table
    exon_table_builds: tuple[str, ...] = ("GRCh38",)
    # D170 (SB1-D5): registry scope
    registry_max_entries: int = 10
    registry_links_only: bool = True
    # D172 (SB1-D7) and D173 (SB1-D8)
    prior_report_input: str = "coded_entry_only"
    design_bed_source: str = "user_supplied"
    # D174 (SB1-D9) and D175 (SB1-D10)
    release_split: str = "2a_2b_r1_2c_r2"
    transcript_basis: tuple[str, ...] = ("MANE Select",)
    # D30 / D25 (S02 section 3): sources that may not feed a probe panel
    panel_source_denylist: tuple[str, ...] = ("gnomAD",)

    def labels(self) -> dict[str, str]:
        """Field name -> label, only for the fields that are still at their default value."""
        default = Assumptions()
        mapping = {
            "operator_profile": "D26",
            "chain_licence_record": "D26",
            "legal_review_record": "D31",
            "companion_assays": "D29",
            "ledger_home": "D166",
            "missing_pipeline": "D167",
            "exon_table_builds": "D169",
            "registry_max_entries": "D170",
            "registry_links_only": "D170",
            "prior_report_input": "D172",
            "design_bed_source": "D173",
            "release_split": "D174",
            "transcript_basis": "D175",
            "panel_source_denylist": "D25",
        }
        assert set(mapping) == {f.name for f in fields(self)}
        return {name: label(decision) for name, decision in mapping.items() if getattr(self, name) == getattr(default, name)}


DEFAULTS = Assumptions()

__all__ = ["DECISIONS", "DEFAULTS", "DEFAULT_ASSUMED", "NOTHING_SENT", "NOTICE", "SYNTHETIC_NOTICE", "Assumptions", "DecisionInfo", "label"]
