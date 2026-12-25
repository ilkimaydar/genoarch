"""Integration shims: small local models for the stages that feed S16 or take its output, written from section 2 of their specs (S02, S03, S04, S05).

No package exists yet for Steps 2 to 5, so nothing is imported for them. Each shim copies only the fields S16 uses and is named after its stage. When the real
package appears, replace the shim and keep the function names. Field names that no spec fixes are marked UNVERIFIED. Research use only.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Optional

from .model import S16InputError

PERMIT_VALUES = (True, False, "n/a")  # S02 section 2: permits.{singleton, recessive, denovo, segregation, mito}: true | false | "n/a"
PREFILL_STATUS = "prefilled_unconfirmed"  # UNVERIFIED: S04 section 2 names the evidence `status` field but this text does not list its values


@dataclass(frozen=True)
class S02Report:
    """The part of S02's report that S16 reads: `permits` (segregation) and `relatedness` rows `{a, b, kinship, mendel_error_rate, state}`. Integration shim."""

    permits: Mapping[str, Any] = field(default_factory=dict)
    relatedness: tuple[Mapping[str, Any], ...] = ()

    @classmethod
    def from_dict(cls, report: Mapping[str, Any]) -> "S02Report":
        """Read the two blocks from an S02 report mapping; a malformed block is the caller's bug (`S16InputError`)."""
        if not isinstance(report, Mapping):
            raise S16InputError("E_S02_TYPE", "s02")
        permits = report.get("permits", {})
        rows = report.get("relatedness") or []
        if not isinstance(permits, Mapping) or any(v not in PERMIT_VALUES for v in permits.values()) or not isinstance(rows, (list, tuple)):
            raise S16InputError("E_S02_TYPE", "s02.permits")
        return cls(dict(permits), tuple(dict(r) for r in rows if isinstance(r, Mapping)))


@dataclass(frozen=True)
class S03Handoff:
    """What S03 receives (S16 section 2, hand-offs): the pedigree block, the origin, and whether de novo and segregation calls are withheld
    (PEDIGREE_INCONSISTENT withholds them; PEDIGREE_INVALID means no pedigree could be used). Integration shim."""

    pedigree: Optional[Mapping[str, Any]]
    origin: Optional[Mapping[str, Any]]
    withhold_denovo_and_segregation: bool
    abstention_code: Optional[str]


@dataclass(frozen=True)
class S04Prefill:
    """A PP1 or BS4 evidence item for S04 to pre-fill under mandatory human confirmation (S16 section 2: `points`, `criterion`, `ruleset`, `pp4_coupled`).
    A research triage item, not a classification. The citation is left to the human (S04 section 4.4 asks for one). Integration shim; `status` is UNVERIFIED."""

    variant: Optional[str]
    code: str
    strength: str
    points: float
    ruleset: str
    pp4_coupled: bool
    status: str = PREFILL_STATUS
    source: str = "S16"
    human_confirmation_required: bool = True
    citation: Optional[str] = None


@dataclass(frozen=True)
class S05NextEvidence:
    """One row for S05's `NextEvidence` list. S05's `source` is a Literal of S01, S03, S04 and S05, so "S16" is a spec conflict (see the README); `target_ranks`
    is empty because S16 does not know S05's hypothesis ranks. Integration shim."""

    kind: str
    source: str
    target_ranks: tuple[int, ...]
    detail: str
    gain: Optional[float]


def s03_handoff(output: Mapping[str, Any]) -> S03Handoff:
    """Build S03's hand-off from an S16 output."""
    codes = [a["code"] for a in output.get("abstentions", [])]
    withheld = "PEDIGREE_INCONSISTENT" in codes or "PEDIGREE_INVALID" in codes
    return S03Handoff(output.get("pedigree"), output.get("origin"), withheld, codes[0] if codes else None)


def s04_prefill(output: Mapping[str, Any], variant_id: Optional[str] = None) -> Optional[S04Prefill]:
    """The S04 pre-fill of an S16 output, or None when there is no scored PP1 or BS4 item (abstained, not applicable, or criterion none)."""
    seg = output.get("segregation")
    if not seg or seg.get("status") != "OK" or seg.get("criterion") not in ("PP1", "BS4"):
        return None
    labels = {"VeryStrong": "very_strong", "Strong": "strong", "Moderate": "moderate", "Supporting": "supporting"}
    strength = labels.get(seg["strength_tavtigian"], "supporting")
    return S04Prefill(variant_id, seg["criterion"], strength, float(seg["points"]), seg["ruleset"], bool(seg["pp4_coupled"]))


def s05_next_evidence(output: Mapping[str, Any], pedigree_parents: Optional[set[str]] = None) -> list[S05NextEvidence]:
    """`NextEvidence` rows from `next_best_tests` (or, for an abstention, from its `resolves_with` list): `parental_genotypes` for a parent of the proband,
    otherwise `segregation`. `pedigree_parents` is the set of ids of the proband's parents."""
    parents = pedigree_parents or set()
    from_abstention = [r for a in output.get("abstentions", []) for r in a.get("resolves_with", []) if "id" in r]
    items = (output.get("segregation") or {}).get("next_best_tests") or from_abstention
    rows = []
    for item in items:
        gain = item.get("expected_log10_bf_gain", item.get("value"))
        rows.append(S05NextEvidence("parental_genotypes" if item["id"] in parents else "segregation", "S16", (), f"genotype relative {item['id']}", gain))
    return rows


__all__ = ["PERMIT_VALUES", "PREFILL_STATUS", "S02Report", "S03Handoff", "S04Prefill", "S05NextEvidence", "s03_handoff", "s04_prefill", "s05_next_evidence"]
