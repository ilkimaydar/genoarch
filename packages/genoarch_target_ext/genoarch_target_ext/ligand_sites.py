"""S10 backlog task 8: observed-ligand sites with a reviewed additive-ligand exclusion list, and UniProt feature priors. Research use only.

The spec says the exclusion list is owned by this task and that the owner reviews it (S10 section 10, task 8). No list ships as reviewed: a list carries a
review state, and the default mode (DEFAULT_ASSUMED, key `ligand_exclusion`) withholds the observed-ligand sites until a reviewed list is supplied. The
alternative, `provisional_flagged`, uses an unreviewed list and flags every run with `exclusion_list_unreviewed`. Nothing here signs a review: the review
record is data that a person fills in.

Ligand codes in the examples are SYNTHETIC placeholders, not component ids of real compounds. UniProt feature type names are UNVERIFIED (this package's
reading of the service); features of type domain or region are context only and never become sites (S10 section 4, step 6 and the `uniprot_curated` basis).
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any

from genoarch_connectors.adapters.uniprot import UniProtRecord as ConnectorUniProtRecord
from genoarch_schema import sha256_hex
from genoarch_structure.config import DEFAULT_CONFIG
from genoarch_structure.evidence import CuratedFeature, S10Evidence
from genoarch_structure.sites import curated_sites, observed_ligand_sites
from pydantic import BaseModel, ConfigDict, field_validator

from .defaults import DEFAULT_SETTINGS, Settings

CODE = re.compile(r"^[A-Z0-9][A-Z0-9-]{0,7}$")  # shape of a ligand code: UNVERIFIED; the hyphen admits the SYNTHETIC placeholders such as ADD-SYN
REVIEW_STATES = ("unreviewed", "reviewed")
REVIEWER_ROLE = "owner_or_delegate_exclusion_list_review"  # a role, never a name (identifier hygiene)
BINDING_TYPES = {"binding site": "binding", "active site": "active_site"}  # UniProt feature type names: UNVERIFIED
CONTEXT_TYPES = ("domain", "region")


class ExclusionList(BaseModel):
    """The additive-ligand exclusion list and its review record. `list_digest` is computed, never supplied."""

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)

    ligand_codes: tuple[str, ...]
    review_state: str = "unreviewed"
    reviewer_role: str | None = None
    reviewed_on: date | None = None
    synthetic: bool = True  # the shipped examples are SYNTHETIC; a real list is the owner's to supply

    @field_validator("ligand_codes")
    @classmethod
    def _codes(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if not all(CODE.match(c) for c in value):
            raise ValueError("a ligand code is one to eight upper-case letters, digits or hyphens")
        if len(set(value)) != len(value):
            raise ValueError("a ligand code appears twice")
        return tuple(sorted(value))

    @field_validator("review_state")
    @classmethod
    def _state(cls, value: str) -> str:
        if value not in REVIEW_STATES:
            raise ValueError("review_state is unreviewed or reviewed")
        return value

    def model_post_init(self, _context: Any) -> None:
        if self.review_state == "reviewed" and (self.reviewer_role != REVIEWER_ROLE or self.reviewed_on is None):
            raise ValueError("a reviewed list names the reviewer role and the review date")

    @property
    def list_digest(self) -> str:
        return sha256_hex({"ligand_codes": list(self.ligand_codes), "review_state": self.review_state})


@dataclass(frozen=True)
class ExclusionDecision:
    """What the evidence gets: the codes to apply (None withholds observed-ligand sites), the flags and the DEFAULT_ASSUMED record."""

    codes: tuple[str, ...] | None
    flags: tuple[str, ...]
    note: str
    assumption: dict[str, Any]
    list_digest: str | None


def resolve_exclusion(listing: ExclusionList | None, settings: Settings = DEFAULT_SETTINGS) -> ExclusionDecision:
    assumption = settings.assumption("ligand_exclusion")
    if listing is None:
        return ExclusionDecision(None, ("observed_ligand_sites_withheld",), "no exclusion list was supplied", assumption, None)
    if listing.review_state == "reviewed":
        return ExclusionDecision(listing.ligand_codes, (), "reviewed list applied; the setting was not needed", {}, listing.list_digest)
    if settings.ligand_exclusion == "provisional_flagged":
        return ExclusionDecision(
            listing.ligand_codes, ("exclusion_list_unreviewed",), "unreviewed list applied under the provisional setting", assumption, listing.list_digest
        )
    return ExclusionDecision(
        None,
        ("observed_ligand_sites_withheld", "exclusion_list_unreviewed"),
        "the list is unreviewed, so observed-ligand sites are withheld",
        assumption,
        listing.list_digest,
    )


def apply_exclusion(evidence: S10Evidence, listing: ExclusionList | None, settings: Settings = DEFAULT_SETTINGS) -> tuple[S10Evidence, ExclusionDecision]:
    decision = resolve_exclusion(listing, settings)
    update = {"ligand_exclusion": list(decision.codes) if decision.codes is not None else None}
    return evidence.model_copy(update=update), decision


def curated_from_uniprot(record: ConnectorUniProtRecord) -> tuple[list[CuratedFeature], list[dict[str, Any]]]:
    """Binding and active-site features become curated priors; domain and region features are context only. Features without a range are listed."""
    priors: list[CuratedFeature] = []
    context: list[dict[str, Any]] = []
    for feature in record.features:
        kind = feature.type.strip().lower()
        if kind in BINDING_TYPES:
            if feature.start is None or feature.end is None or feature.start > feature.end:
                context.append({"type": kind, "range": None, "use": "skipped: no usable range"})
                continue
            priors.append(CuratedFeature(feature_type=BINDING_TYPES[kind], residues=list(range(feature.start, feature.end + 1))))
        elif kind in CONTEXT_TYPES:
            context.append({"type": kind, "range": [feature.start, feature.end], "use": "context only; never a site"})
    return priors, context


def site_preview(evidence: S10Evidence, asof: date, settings: Settings = DEFAULT_SETTINGS, listing: ExclusionList | None = None) -> dict[str, Any]:
    """Observed-ligand and curated sites as the sibling engine builds them from this evidence, before any detector or calibration. Not a ranking."""
    prepared, decision = apply_exclusion(evidence, listing, settings)
    observed, notes = observed_ligand_sites(prepared.ligand_contacts, prepared.ligand_exclusion, asof, DEFAULT_CONFIG.min_shared_residues)
    curated = curated_sites(prepared.curated_features)
    return {
        "observed_ligand": [{"residues": list(d.residues), "ligands_seen": list(d.ligands_seen)} for d in observed],
        "uniprot_curated": [{"residues": list(d.residues)} for d in curated],
        "notes": sorted(notes),
        "flags": list(decision.flags),
        "exclusion": {"note": decision.note, "list_digest": decision.list_digest, "assumptions": [decision.assumption] if decision.assumption else []},
    }


def listing_from_mapping(payload: Mapping[str, Any]) -> ExclusionList:
    """Read a list from a JSON-like mapping. Unknown keys are refused by the model; the error text keeps field paths only."""
    return ExclusionList(**dict(payload))
