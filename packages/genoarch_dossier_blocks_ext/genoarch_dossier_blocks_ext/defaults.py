"""DEFAULT_ASSUMED: the owner decisions of SB12 section 10 that this package builds under, in one settings object.

Tasks that SB12 flags OWNER are built under the spec's recommended default (R13 brief, item 9). Every output that depends on such a decision
carries a ``DefaultLabel`` with the decision id and the choice. The choices sit in ``DefaultSettings``; a value that differs from the spec's
default is labelled OWNER_SETTING instead (the caller supplied it, no owner answer is recorded). A LICENCE-flagged source is read from a
fixture only and stays UNVERIFIED; its label names the register row the assumption rests on.
"""

from __future__ import annotations

from typing import Dict, List, Literal, Optional, Tuple

from .base import Ext


class DefaultLabel(Ext):
    label: Literal["DEFAULT_ASSUMED", "OWNER_SETTING"]
    decision_id: str
    choice: str
    spec_ref: str


class DefaultSettings(Ext):
    """One field per recommended default. Field values are the closed options named in SB12 section 10."""

    d3_registry_partner: Literal["none_named_move_15c_to_r2", "partner_named_r1", "ctgov_observational_only"] = "none_named_move_15c_to_r2"
    d4_patent_release: Literal["later", "r2", "drop"] = "later"
    d7_unsigned_rows: Literal["internal_banner_partner_refuses", "partner_share_disabled", "drop_15d"] = "internal_banner_partner_refuses"
    d8_classification: Literal["none_link_out", "person_labels", "rule_after_gold"] = "none_link_out"
    # SB12 names no agreement threshold for a classification rule: None means no rule is ever accepted (UNVERIFIED)
    d8_min_agreement: Optional[float] = None
    d9_assay_table_owner: Literal["named_reviewer", "literature_only"] = "named_reviewer"
    d9_probes: Literal["excluded", "included_share_alike"] = "excluded"
    d10_funding_release: Literal["later", "r2_grants_only", "r2_plus_reporter"] = "later"
    # OD-136 option A: the shared forbidden-content gate (V04 SG-1) is a release condition
    od136_sg1_release_condition: bool = True


DEFAULT_SETTINGS = DefaultSettings()

# decision id -> (settings fields, topic, where the recommended default is written)
DECISIONS: Dict[str, Tuple[Tuple[str, ...], str, str]] = {
    "SB12-D3": (("d3_registry_partner",), "registry partner for 15c", "SB12 section 10, owner decision SB12-D3"),
    "SB12-D4": (("d4_patent_release",), "release of the patent block 15e", "SB12 section 10, owner decision SB12-D4"),
    "SB12-D7": (("d7_unsigned_rows",), "regulatory reviewer and unsigned rows", "SB12 section 10, owner decision SB12-D7"),
    "SB12-D8": (("d8_classification", "d8_min_agreement"), "classes of outcome measures", "SB12 section 10, owner decision SB12-D8"),
    "SB12-D9": (("d9_assay_table_owner", "d9_probes"), "assay-table owner and probes", "SB12 section 10, owner decision SB12-D9"),
    "SB12-D10": (("d10_funding_release",), "release of the funding block 15f and RePORTER", "SB12 section 10, owner decision SB12-D10"),
    "OD-136": (("od136_sg1_release_condition",), "shared forbidden-content gate as release condition", "SB12 section 10, task SB12-03 (OD-136)"),
}

# LICENCE-flagged sources: id -> (what the assumption is, where it was read). All stay UNVERIFIED and are read from fixtures only.
LICENCE_ASSUMPTIONS: Dict[str, Tuple[str, str]] = {
    "L02A-45": (
        "attribution terms from the classic copy (credit the source, show the processing date, describe modifications); modern page unread",
        "L02A register row 45",
    ),
    "LICENCE:grants.gov": ("terms page not read; the non-endorsement notice is printed as required", "SB12 section 3, Grants.gov row"),
    "LICENCE:patent_sources": ("terms of all five candidate sources unread; none enabled", "SB12 section 3, patent row"),
    "LICENCE:cellosaurus_impc": ("terms unread", "SB12 section 3, Cellosaurus row"),
    "LICENCE:hpscreg": ("the API page states no licence", "SB12 section 3, hPSCreg row"),
    "LICENCE:probes_portal": ("share-alike licence stated; probes stay out of R1", "SB12 section 3 (G02-042) and SB12-D9"),
    "LICENCE:orphadata_expert_centres": (
        "expert-centre file name, location and rhythm unverified; CC BY 4.0 for the Science files",
        "SB12 section 3; L02A register row 05",
    ),
}


def label(decision_id: str, settings: DefaultSettings = DEFAULT_SETTINGS) -> DefaultLabel:
    """The label for one decision: DEFAULT_ASSUMED while every field equals the spec's default, OWNER_SETTING otherwise."""
    fields, _topic, spec_ref = DECISIONS[decision_id]
    same = all(getattr(settings, name) == getattr(DEFAULT_SETTINGS, name) for name in fields)
    choice = "; ".join(f"{name}={getattr(settings, name)}" for name in fields)
    return DefaultLabel(label="DEFAULT_ASSUMED" if same else "OWNER_SETTING", decision_id=decision_id, choice=choice, spec_ref=spec_ref)


def labels(settings: DefaultSettings, *decision_ids: str) -> List[DefaultLabel]:
    """Labels for several decisions, ordered by decision id."""
    return [label(d, settings) for d in sorted(set(decision_ids))]


def licence_label(source_id: str) -> DefaultLabel:
    """The label of a LICENCE-flagged source read from a fixture only (always DEFAULT_ASSUMED, never a verified licence)."""
    choice, spec_ref = LICENCE_ASSUMPTIONS[source_id]
    return DefaultLabel(label="DEFAULT_ASSUMED", decision_id=source_id, choice=choice, spec_ref=spec_ref)
