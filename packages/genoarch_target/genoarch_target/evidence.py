"""Evidence normaliser (backlog B4): which direction rows may decide, which are kept for audit only.

S09 section 4: Open Targets `directionOnTarget` is used by source type. Most directions are assumed from the evidence type; mouse knockouts are out of
species; clinical-precedence rows are class C. Such rows stay in `mechanism.evidence` with `used: false`. Curated gene-disease sources (G2P, Orphanet,
ClinGen dosage) may decide at tier 2; a result on the case variant or PVS1 applied at Strong or above decides at tier 1.

The datasource ids in `DATASOURCES` are my labels: the live id strings are UNVERIFIED (SB9 section 3). An unknown datasource is refused, not guessed.
"""

from __future__ import annotations

from typing import Any, Iterable, Sequence

from .models import EvidenceRowIn, Variant
from .vocab import CLASSES, PVS1_STRENGTHS

# datasource -> (level, strength, source text, class C?)
DATASOURCES: dict[str, tuple[str, str, str, bool]] = {
    "gene2phenotype": ("curated_gene_disease", "curated", "gene2phenotype row via Open Targets evidences (directionOnTarget)", False),
    "orphanet": ("curated_gene_disease", "curated", "orphanet row via Open Targets evidences (directionOnTarget)", False),
    "clinvar": ("variant_class_rule", "assumed", "clinvar row via Open Targets evidences (directionOnTarget)", False),
    "impc": ("mouse_model", "assumed", "impc row via Open Targets evidences (directionOnTarget)", False),
    "chembl": ("drug_precedent", "assumed", "clinical precedence (ChEMBL-derived) via Open Targets", True),
    "case_functional": ("variant_functional", "curated", "functional result on the case variant", False),
}


class UnknownDatasource(ValueError):
    """A direction row names a datasource that is not in the registry."""


def normalise_row(row: EvidenceRowIn, variant_ids: Iterable[str], masked_tiers: Sequence[int] = ()) -> dict[str, Any]:
    """One audit entry `{source, level, asserted, strength, used, [date], [pin]}` plus the private helper keys `_tier` and `_scope`."""
    if row.datasource not in DATASOURCES:
        raise UnknownDatasource(f"unknown datasource {row.datasource!r}; known: {sorted(DATASOURCES)}")
    level, strength, source, class_c = DATASOURCES[row.datasource]
    asserted = [c for c in CLASSES if c in row.asserted]
    tier = 1 if level == "variant_functional" else 2 if (level == "curated_gene_disease") else None
    used = tier is not None and strength == "curated" and row.species == "human" and not class_c and bool(asserted)
    if level == "variant_functional" and row.variant_id not in set(variant_ids):
        used = False  # a result on some other variant does not decide this case (S09 section 4, tier 1)
    if tier in masked_tiers:
        used = False  # novel-gene stratum (S09 section 5)
    entry: dict[str, Any] = {"source": source, "level": level, "asserted": asserted, "strength": strength, "used": used}
    if row.date:
        entry["date"] = row.date
    if row.pin:
        entry["pin"] = row.pin
    entry["_tier"] = tier if used else None
    entry["_scope"] = row.scope_consequences
    return entry


def pvs1_entry(variants: Sequence[Variant], masked_tiers: Sequence[int] = ()) -> dict[str, Any] | None:
    """Tier 1 evidence from S04: PVS1 applied at Strong or above on a case variant (S09 section 4; the strength threshold is my pick)."""
    for variant in variants:
        for code in variant.acmg.codes if variant.acmg else []:
            if code.code.upper() == "PVS1" and code.strength and code.strength.replace(" ", "").replace("_", "").lower() in PVS1_STRENGTHS:
                used = 1 not in masked_tiers
                return {
                    "source": f"S04 PVS1 applied at {code.strength} on {variant.id}",
                    "level": "variant_class_rule",
                    "asserted": ["LoF"],
                    "strength": "curated",
                    "used": used,
                    "_tier": 1 if used else None,
                    "_scope": None,
                }
    return None


def pvs1_applied(variants: Sequence[Variant]) -> bool:
    """True when S04 applied PVS1 at any strength: it then requires LoF in the set (S09 section 4, "Consistency")."""
    return any(code.code.upper() == "PVS1" for v in variants for code in (v.acmg.codes if v.acmg else []))


def dosage_entry(hi_score: int | None, pin: str | None, date: str | None, masked_tiers: Sequence[int] = ()) -> dict[str, Any] | None:
    """Tier 2 evidence from the ClinGen dosage curation read through 4c: haploinsufficiency score 3 asserts LoF (S09 section 4; class D, request-scoped)."""
    if hi_score != 3:
        return None
    used = 2 not in masked_tiers
    entry: dict[str, Any] = {"source": "clingen dosage HI 3 via 4c", "level": "curated_gene_disease", "asserted": ["LoF"], "strength": "curated", "used": used}
    if pin:
        entry["pin"] = pin
    if date:
        entry["date"] = date
    entry["_tier"] = 2 if used else None
    entry["_scope"] = None
    return entry


def public(entry: dict[str, Any]) -> dict[str, Any]:
    """The entry without the private helper keys, as it is written to the output."""
    return {k: v for k, v in entry.items() if not k.startswith("_")}
