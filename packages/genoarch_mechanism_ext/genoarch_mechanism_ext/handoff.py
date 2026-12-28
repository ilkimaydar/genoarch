"""The S06 to S07 mechanism hand-off (integration shim; VER13-022 and IFC04 theme TH20, option a).

S06's verdict has no mechanism per gene (its keys are abstentions, families, gene, llr, llr_ci80 and verdict), and S07 needs one of six values per candidate.
Until the spec change that adds it (AM11) is built, this shim takes the mechanism from a map the caller supplies, never from the S06 verdict, and sets
`unknown` for every gene without an entry. `unknown` makes the S07 lane return an LR of 1 (uninformative), so the shim lists those candidates by id
instead of letting that happen silently. Nothing here guesses a mechanism.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Optional

from genoarch_omics import BundleInvalid, Candidate, parse_model

from .defaults import theme_label

MECHANISMS = ("LoF_NMD", "LoF_other", "splice", "dosage", "GoF_DN", "unknown")
"""The six values of S07's `Candidate.mechanism` (read from the `genoarch_omics` model)."""


@dataclass(frozen=True)
class Handoff:
    """The S07 candidates and what the hand-off could not fill."""

    candidates: tuple[Candidate, ...]
    unknown: tuple[str, ...]
    note: str
    labels: tuple[dict[str, str], ...]


def s07_candidates(genes: Sequence[Mapping[str, Any]], mechanisms: Optional[Mapping[str, str]] = None) -> Handoff:
    """Build S07 candidates from S05/S06 gene rows (`id`, `gene_symbol`, `prior`, optional `variant`, `s04_bin`, `expected_fc`) and a caller-supplied
    mechanism map (gene symbol to one of `MECHANISMS`). A symbol with no entry gets `unknown`; an entry outside the six values is refused by place."""
    chosen = dict(mechanisms or {})
    bad = sorted(symbol for symbol, value in chosen.items() if value not in MECHANISMS)
    if bad:
        raise BundleInvalid([f"mechanisms.{symbol}" for symbol in bad])
    candidates, unknown = [], []
    for row in genes:
        mechanism = chosen.get(str(row.get("gene_symbol")), "unknown")
        candidates.append(parse_model(Candidate, {**dict(row), "mechanism": mechanism}))
        if mechanism == "unknown":
            unknown.append(str(row.get("id")))
    note = (
        "no mechanism was supplied for these candidates; S07 gives them an LR of 1 (uninformative)" if unknown else "every candidate has a supplied mechanism"
    )
    return Handoff(tuple(candidates), tuple(sorted(unknown)), note, (theme_label("TH20"),))
