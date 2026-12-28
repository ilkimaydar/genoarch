"""Mechanism-class inference (S09 section 4 and 5): a set over {LoF, GoF, DN}, from variant class and tiered evidence, never a vote.

Order: (1) the admissible classes from the case variants (the bound); (2) the tier by precedence: tier 1 direct, tier 2 curated, tier 3 learned and
calibrated, the first that has usable evidence; (3) the set is that tier's set intersected with the bound; (4) hard consistency checks; (5) an
abstention code whenever the set is empty, spans opposite directions, or contradicts S04. A failure to know is an abstention, never a guess.

Multiple variants: the bound is the union of the per-variant bounds (my pick: the spec does not say; a union keeps the true class inside the set).
Several curated sources: the union of their sets (S09 section 4); a source whose scope does not cover the case variants widens to the bound.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Sequence

from . import conformal
from .evidence import dosage_entry, normalise_row, public, pvs1_applied, pvs1_entry
from .modality import spans_opposite_directions
from .models import EvidenceRowIn, Tier3Input, Variant
from .vocab import CLASSES, INFRAME, MISSENSE, SPLICE_CLASS, TRUNCATING, WHOLE_GENE


def consequence_class(consequence: str) -> str:
    """truncating, whole_gene, splice, inframe, missense, or other (other is out of domain, for instance a non-coding variant)."""
    if consequence in WHOLE_GENE:
        return "whole_gene"
    if consequence in TRUNCATING:
        return "truncating"
    if consequence in SPLICE_CLASS:
        return "splice"
    if consequence in INFRAME:
        return "inframe"
    if consequence in MISSENSE:
        return "missense"
    return "other"


def variant_bound(variants: Sequence[Variant]) -> tuple[set[str], list[str], bool]:
    """(admissible classes, notes, out_of_domain). No variants: all three, with a note. Any variant of another class: out of domain."""
    if not variants:
        return set(CLASSES), ["no case variant given: the bound does not narrow the set"], False
    bound: set[str] = set()
    notes: list[str] = []
    for variant in variants:
        kind = consequence_class(variant.consequence)
        if kind == "other":
            return set(), [f"variant class outside the domain of this step: {variant.consequence}"], True
        nmd = variant.nmd or "unknown"
        if kind == "whole_gene" or (kind == "truncating" and nmd == "predicted"):
            bound |= {"LoF"}
        else:
            bound |= set(CLASSES)
            if kind == "truncating" and nmd == "unknown":
                notes.append(f"NMD status unknown for {variant.id}: a truncation is not narrowed to LoF")
    return bound, notes, False


def ordered(classes: set[str]) -> list[str]:
    """Classes in the fixed order LoF, GoF, DN."""
    return [c for c in CLASSES if c in classes]


@dataclass
class MechanismResult:
    """The mechanism block plus the abstention code, the ledger fields and the notes that are not part of the output."""

    mech_set: list[str] = field(default_factory=list)
    tier: int | None = None
    evidence: list[dict[str, Any]] = field(default_factory=list)
    consistency: list[dict[str, Any]] = field(default_factory=list)
    code: str | None = None
    guarantee: str = "none"
    n_cal: dict[str, int] | None = None
    q_hat: dict[str, float | None] | None = None
    alpha_spent: float | None = None
    stratum: str = "no_evidence"
    conflicting: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def block(self) -> dict[str, Any]:
        """The `mechanism` object of S09Output."""
        return {"set": list(self.mech_set), "tier": self.tier, "evidence": self.evidence, "consistency": self.consistency}


def infer_mechanism(
    variants: Sequence[Variant],
    moi: str | None,
    rows: Sequence[EvidenceRowIn],
    *,
    alpha: float,
    hi_score: int | None = None,
    dosage_pin: str | None = None,
    dosage_date: str | None = None,
    tier3: Tier3Input | None = None,
    novel_gene: bool = False,
) -> MechanismResult:
    """Infer the mechanism set for one gene, disease and variant set. See the module docstring for the order of steps.

    `novel_gene` masks tier 1 and 2 evidence (the evaluation stratum of S09 section 5): those rows stay in the audit list with `used: false`.
    """
    res = MechanismResult()
    masked = (1, 2) if novel_gene else ()
    first = variants[0].consequence if variants else "no_variant"
    res.stratum = f"no_evidence|{moi or 'unknown'}|{first}"
    bound, bound_notes, out_of_domain = variant_bound(variants)
    res.notes.extend(bound_notes)
    ids = [v.id for v in variants]
    entries = [normalise_row(row, ids, masked) for row in rows]
    for extra in (pvs1_entry(variants, masked), dosage_entry(hi_score, dosage_pin, dosage_date, masked)):
        if extra is not None:
            entries.append(extra)
    res.evidence = [public(e) for e in entries]
    if out_of_domain:
        res.code = "OUT_OF_DOMAIN_VARIANT_CLASS"
        return res

    consequences = {v.consequence for v in variants}
    tier1 = [e for e in entries if e["_tier"] == 1]
    tier2 = [e for e in entries if e["_tier"] == 2]
    compatible = True
    chosen: set[str] = set()
    if tier1:
        res.tier = 1
        for e in tier1:
            chosen |= set(e["asserted"])
    elif tier2:
        res.tier = 2
        for e in tier2:
            scope = e["_scope"]
            if scope is not None and consequences and not consequences & set(scope):
                compatible = False  # outside the assertion's scope: it cannot narrow the set (S09 section 4)
                chosen |= bound
            else:
                chosen |= set(e["asserted"])
    elif tier3 is not None:
        res.tier = 3
        small = conformal.too_small_classes(tier3.n_cal, alpha)
        q = {c: (math_inf() if (tier3.q_hat[c] is None or c in small) else tier3.q_hat[c]) for c in CLASSES}
        chosen = conformal.prediction_set(tier3.p_hat, q)
        res.n_cal = dict(tier3.n_cal)
        res.q_hat = {c: (None if (tier3.q_hat[c] is None or c in small) else tier3.q_hat[c]) for c in CLASSES}
        res.guarantee, res.alpha_spent = "class_conditional", alpha
        res.evidence.append(
            {"source": f"S09 learned model {tier3.model_id}", "level": "constraint_prior", "asserted": ordered(chosen), "strength": "learned", "used": True}
        )
        res.conflicting = [c for c in small if c in chosen]
    res.stratum = f"tier{res.tier}|{moi or 'unknown'}|{first}" if res.tier else f"no_evidence|{moi or 'unknown'}|{first}"
    if res.tier in (1, 2):
        res.guarantee = "curated_assertion"
    res.mech_set = ordered(chosen & bound) if res.tier else []

    if res.tier in (1, 2):
        pvs1_ok = (not pvs1_applied(variants)) or "LoF" in res.mech_set
        res.consistency.append({"check": "S04 PVS1 not applied, or set includes LoF", "ok": pvs1_ok})
        if res.tier == 2:
            res.consistency.append({"check": "case variant class compatible with the assertion", "ok": compatible})
    elif res.tier == 3:
        pvs1_ok = (not pvs1_applied(variants)) or "LoF" in res.mech_set
        if not pvs1_ok:
            res.consistency.append({"check": "S04 PVS1 not applied, or set includes LoF", "ok": False})
    else:
        pvs1_ok = True
    if res.tier is None:
        res.code = "MECHANISM_UNKNOWN"
    elif not res.mech_set and chosen and not (chosen & bound):
        res.code = "MECHANISM_INCONSISTENT_WITH_S04"  # an empty intersection with the bound (S09 section 4, "Consistency")
    elif not res.mech_set:
        res.code = "MECHANISM_UNKNOWN"  # an empty learned set carries no direction
    elif not pvs1_ok:
        res.code = "MECHANISM_INCONSISTENT_WITH_S04"
    elif spans_opposite_directions(res.mech_set):
        res.code = "CALIBRATION_TOO_SMALL" if (res.tier == 3 and set(res.conflicting) & set(res.mech_set)) else "MECHANISM_CONFLICT"
    return res


def math_inf() -> float:
    """Positive infinity, kept in one place so that `q_hat` JSON writes None for it."""
    return float("inf")
