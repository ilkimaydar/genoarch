"""Disease resolver (task B3, spec 4.1): ORPHA and MONDO ids through injected alignment rows, with the ambiguity rules.

The spec says: one-to-one is `exact`; group or subtype relations are `broader` or `narrower`; several plausible ids are `ambiguous`; an id with no rare-disease
entry is `none`. The rule set below (R-M1 to R-M5) is this package's reading of those sentences (UNVERIFIED): the spec gives no more detail. The real Orphadata
alignment files and the Open Targets `dbXRefs` are not ingested here (their December 2026 format is undocumented in the spec).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .vocab import VIA_ORDER

RELATIONS = ("exact", "broader", "narrower")


def system_of(disease_id: str) -> str:
    """`orpha`, `mondo` or `other` (a SYNTH id counts by its prefix, as the example names them: SYNTH:ORPHA_*, SYNTH:MONDO_*)."""
    if disease_id.startswith(("ORPHA:", "SYNTH:ORPHA_")):
        return "orpha"
    if disease_id.startswith(("MONDO:", "SYNTH:MONDO_")):
        return "mondo"
    return "other"


@dataclass(frozen=True)
class Alignment:
    """One alignment row: `from_id` relates to `to_id` as exact, broader or narrower, found through `via` (orphadata_alignment or open_targets_dbxref)."""

    from_id: str
    to_id: str
    relation: str
    via: str

    def __post_init__(self) -> None:
        if self.relation not in RELATIONS:
            raise ValueError(f"unknown relation '{self.relation}'")
        if self.via not in VIA_ORDER:
            raise ValueError(f"unknown alignment route '{self.via}'")


@dataclass(frozen=True)
class Resolution:
    status: str
    orpha: tuple[str, ...]
    mondo: tuple[str, ...]
    via: tuple[str, ...]

    @property
    def ids(self) -> tuple[str, ...]:
        """All identifiers that fit, ORPHA first, in the order the message lists them."""
        return tuple(dict.fromkeys(self.orpha + self.mondo))


def resolve(disease_id: str, alignments: list[Alignment], known_ids: frozenset[str]) -> Resolution:
    """R-M1 an id that is neither known nor aligned has no rare-disease entry: `none`.
    R-M2 a known id with no alignment resolves to itself: `exact`.
    R-M3 with exact alignments: `exact` when each system has at most one exact target, `ambiguous` when a system has several.
    R-M4 with no exact alignment: one broader or narrower target gives that relation; several targets give `ambiguous`.
    R-M5 `via` lists the routes that contributed, in the fixed order orphadata_alignment, open_targets_dbxref.
    """
    rows = [a for a in alignments if a.from_id == disease_id]
    if not rows and disease_id not in known_ids:
        return Resolution("none", (), (), ())
    own = [disease_id] if disease_id in known_ids else []
    exact = [a for a in rows if a.relation == "exact"]
    pool = exact if exact else rows
    targets = list(dict.fromkeys(own + [a.to_id for a in pool]))
    orpha = tuple(t for t in targets if system_of(t) == "orpha")
    mondo = tuple(t for t in targets if system_of(t) == "mondo")
    via = tuple(v for v in VIA_ORDER if any(a.via == v for a in pool))
    if exact or not rows:
        status: Optional[str] = "ambiguous" if (len(orpha) > 1 or len(mondo) > 1) else "exact"
    else:
        distinct = {a.to_id for a in rows}
        status = rows[0].relation if len(distinct) == 1 else "ambiguous"
    return Resolution(status or "none", orpha, mondo, via)
