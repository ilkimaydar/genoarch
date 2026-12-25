"""Condition facts and context panels (S09 section 4: "Panels are direction-conditioned").

Facts feed the modality table. Each is True, False or None (unknown); unknown stays unknown, and a missing source never becomes False. Panels are
the evidence slots: tractability, safety, constraint, essentiality, expression and structure. Safety flags name the direction they apply to.
No public resource scores gene replacement, splice-switching or allele-selective tractability, so those cells are `not_assessable`, never intractable.
"""

from __future__ import annotations

from typing import Any, Sequence

from .models import OpenTargetsSlice, Upstream, Variant
from .vocab import MODALITY_FAMILY, PREMATURE_STOP, WHOLE_GENE

CONSTRAINT_SOURCE = "Open Targets geneticConstraint (gnomAD)"
ESSENTIALITY_SOURCE = "Open Targets isEssential (DepMap)"
REDUCTION_ROWS = ("total_reduction", "allele_selective_reduction")  # rows whose safety flags are the "decrease" ones
TRACTABILITY_BUCKETS = {"total_reduction": ("small_molecule", "antibody", "protac"), "potentiate_correct_readthrough": ("small_molecule",)}


def derive_facts(variants: Sequence[Variant], ot: OpenTargetsSlice | None, upstream: Upstream | None, tolerance: float) -> dict[str, bool | None]:
    """The nine condition facts for the table. `delivery_feasible` and `coding_sequence_fits_vector` are left to 9b (invariant I2)."""
    facts: dict[str, bool | None] = {"delivery_feasible": None, "coding_sequence_fits_vector": None}
    # heterozygous: every variant het is True; any hom or hemi is False; anything else unknown
    zyg = [v.zygosity for v in variants]
    if zyg and all(z == "het" for z in zyg):
        facts["heterozygous"] = True
    elif any(z in ("hom", "hemi") for z in zyg):
        facts["heterozygous"] = False
    else:
        facts["heterozygous"] = None
    # premature stop or residual protein: a truncation or a missense or in-frame change leaves a product or a stop; a whole-gene deletion leaves none
    states: list[bool | None] = []
    for v in variants:
        if v.consequence in WHOLE_GENE:
            states.append(False)
        elif v.consequence in PREMATURE_STOP or v.consequence in ("missense_variant", "inframe_deletion", "inframe_insertion"):
            states.append(True)
        else:
            states.append(None)
    facts["residual_protein_or_premature_stop"] = True if any(s is True for s in states) else (False if states and all(s is False for s in states) else None)
    # splicing: only a positive result counts; "no splice evidence" is a missing result, not a negative one
    facts["variant_alters_splicing_with_evidence"] = True if any(v.splice_evidence is True for v in variants) else None
    frames = [
        v.exon_context.frame_preserved_if_skipped for v in variants if v.exon_context is not None and v.exon_context.frame_preserved_if_skipped is not None
    ]
    facts["frame_preserved_if_skipping"] = frames[0] if frames else None
    phasing = upstream.s03_phasing if upstream else None
    facts["mutant_allele_distinguishable"] = phasing.mutant_allele_distinguishable if phasing else None
    pathway = upstream.s06_pathway if upstream else None
    facts["pathway_context_available"] = pathway.pathway_context_available if pathway else None
    facts["partial_loss_tolerated"] = _partial_loss_tolerated(ot, tolerance)
    return dict(sorted(facts.items()))


def _partial_loss_tolerated(ot: OpenTargetsSlice | None, tolerance: float) -> bool | None:
    """S09 section 4, row total_reduction: LOEUF at least the cut-off, not essential, and no human LoF disease elsewhere. False if any is known to fail."""
    if ot is None or ot.status != "ok":
        return None
    checks: list[bool | None] = [
        None if ot.lof_oe_upper is None else ot.lof_oe_upper >= tolerance,
        None if ot.is_essential is None else not ot.is_essential,
        None if ot.human_lof_disease_elsewhere is None else not ot.human_lof_disease_elsewhere,
    ]
    if any(c is False for c in checks):
        return False
    return True if all(c is True for c in checks) else None


def constraint_panel(ot: OpenTargetsSlice | None, tolerance: float) -> dict[str, Any]:
    """The raw LOEUF upper bound beside the cut-off. Raw values only, never bins (S09 section 7)."""
    usable = ot is not None and ot.status == "ok"
    return {
        "lof_oe_upper": ot.lof_oe_upper if usable else None,
        "threshold": tolerance,
        "source": CONSTRAINT_SOURCE,
        "version": f"OT {ot.version}" if usable else None,
        **({} if usable and ot.lof_oe_upper is not None else {"status": "not_assessable"}),
    }


def essentiality_panel(ot: OpenTargetsSlice | None) -> dict[str, Any]:
    usable = ot is not None and ot.status == "ok"
    panel: dict[str, Any] = {"is_essential": ot.is_essential if usable else None, "source": ESSENTIALITY_SOURCE}
    if usable and ot.chronos is not None:
        panel["chronos"] = ot.chronos
    if not usable or ot.is_essential is None:
        panel["status"] = "not_assessable"
    return panel


def expression_panel(upstream: Upstream | None, tissues: Sequence[str]) -> dict[str, Any]:
    """Per affected tissue: the S06 median or `covered: false` (the tissue is not covered, which is not the same as not expressed)."""
    rows = {e.uberon: e for e in (upstream.s06_expression or [])} if upstream else {}
    panel: dict[str, Any] = {}
    for tissue in tissues:
        entry = rows.get(tissue)
        if entry is None:
            panel[tissue] = {"covered": None, "median_tpm": None}
        elif not entry.covered:
            panel[tissue] = {"covered": False, "median_tpm": None}
        else:
            panel[tissue] = {"median_tpm": entry.median_tpm}
    return panel


def structure_panel(upstream: Upstream | None, ot: OpenTargetsSlice | None) -> dict[str, Any]:
    s10 = upstream.s10_structure if upstream else None
    if s10 is not None and s10.n_experimental is not None:
        return {"n_experimental": s10.n_experimental, "n_predicted": s10.n_predicted, "source": "S10 structure_resolve"}
    if ot is not None and ot.status == "ok" and ot.pdb_xrefs is not None:
        return {"n_experimental": None, "pdb_xrefs": ot.pdb_xrefs, "source": "Open Targets dbXrefs (fallback)"}
    return {"status": "not_assessable", "source": "S10 structure_resolve"}


def tractability_panel(rows: Sequence[str], ot: OpenTargetsSlice | None) -> list[dict[str, Any]]:
    """One entry per considered row. Only total reduction and potentiation have a public score (small molecule, antibody, PROTAC buckets)."""
    out: list[dict[str, Any]] = []
    for row in rows:
        buckets = TRACTABILITY_BUCKETS.get(row)
        if buckets is None:
            what = {"replacement": "gene replacement", "oligonucleotide": "oligonucleotide"}.get(MODALITY_FAMILY[row], "this modality")
            out.append({"row": row, "source": "none", "status": "not_assessable", "detail": f"no public resource scores {what} tractability"})
        elif ot is None or ot.status != "ok" or ot.tractability is None:
            out.append({"row": row, "source": "Open Targets tractability", "status": "not_assessable", "detail": "tractability not returned"})
        else:
            values = [getattr(ot.tractability, b) for b in buckets]
            names = " and ".join(buckets).replace("_", " ")
            if any(v is True for v in values):
                detail = f"{names} bucket reported true"
            elif all(v is False for v in values):
                detail = f"{names} buckets all false"
            else:
                detail = f"{names} buckets partly unknown"
            out.append({"row": row, "source": "Open Targets tractability", "status": "assessed", "detail": detail})
    return out


def safety_flags(direction: str, ot: OpenTargetsSlice | None, tolerance: float) -> list[dict[str, Any]]:
    """Flags for the direction of effect only: reduction gets LOEUF, essentiality, liabilities and human LoF disease; increase gets GoF disease records."""
    if ot is None or ot.status != "ok":
        return []
    flags: list[dict[str, Any]] = []
    if direction == "decrease":
        if ot.lof_oe_upper is not None and ot.lof_oe_upper < tolerance:
            flags.append({"flag": "LoF-constrained gene", "applies_to": "decrease", "source": "gnomAD via Open Targets", "value": ot.lof_oe_upper})
        if ot.is_essential is True:
            flags.append({"flag": "essential gene", "applies_to": "decrease", "source": ESSENTIALITY_SOURCE, "value": True})
        if ot.safety_liabilities:
            flags.append(
                {"flag": "safety liability recorded", "applies_to": "decrease", "source": "Open Targets safetyLiabilities", "value": len(ot.safety_liabilities)}
            )
        if ot.human_lof_disease_elsewhere is True:
            flags.append({"flag": "human LoF disease recorded elsewhere", "applies_to": "decrease", "source": "Open Targets evidences", "value": True})
    elif direction == "increase":
        if ot.known_gof_disease_elsewhere is True:
            flags.append({"flag": "known GoF disease record", "applies_to": "increase", "source": "Open Targets evidences", "value": True})
    return flags


__all__ = ["derive_facts", "constraint_panel", "essentiality_panel", "expression_panel", "structure_panel", "tractability_panel", "safety_flags"]
