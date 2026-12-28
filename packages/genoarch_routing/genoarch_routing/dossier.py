"""The novel-gene evidence inventory (S08 section 4.5, backlog task 11, the builder only).

The module counts items in the seven categories of the contract (six mirror the ClinGen framework's genetic and experimental evidence, one is context)
and says plainly that this is an informal inventory: no points, no tiers, no classification. "Novel at date D" means the gene has no link to any
disease in the as-of-D pins of the open gene-disease resources passed in (HPO gene-disease files, ClinVar, GenCC, and PanelApp or Orphadata where pinned).
OMIM is never consulted: a lookup that names it is refused.

NOT BUILT (backlog task 11, LICENCE): the curator worksheet, which needs the ClinGen SOP and terms that were not read.

Integration shim: the evidence items arrive as plain records from S03 to S06 (no package exists for those stages), and a candidate is nominated when it
has at least one case-level item and a mechanism verdict other than implausible (S08 section 5 (ii)). The first nominated candidate in the order given
gets the dossier (IMP29 pick: S05 ranks the candidates; S08 names no tie rule).
"""

from __future__ import annotations

from datetime import date
from typing import Any, Dict, List, Mapping, Optional, Sequence

from genoarch_schema import identifier_shape

from .common import DOSSIER_LABEL, RoutingError, envelope, make_abstention, scope_lint, seal
from .contract import CATEGORIES

DISPLAY = {"hpo_genes_to_disease": "the HPO gene-disease files", "clinvar": "ClinVar", "gencc": "GenCC", "panelapp": "PanelApp", "orphadata": "Orphadata"}
GAP_SECOND_PROBAND = "No second unrelated proband."
GAP_SEGREGATION = "No segregation data: parents not sequenced."
GAP_FUNCTION = "No functional assay."


def _check_items(items: Sequence[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    out = []
    for item in items:
        if item.get("category") not in CATEGORIES:
            raise RoutingError("an evidence item has a category outside the contract list")
        note = str(item.get("note", ""))
        if identifier_shape(note, digit_runs=False, phone=False) is not None or scope_lint(note):
            raise RoutingError("an evidence note looks like an identifier or breaks the scope lint")
        out.append({"category": item["category"], "evidence_edge_id": str(item["evidence_edge_id"]), "pin_id": item.get("pin_id"), "note": note})
    return out


def counts_of(items: Sequence[Mapping[str, Any]]) -> Dict[str, int]:
    """Items per category, all seven categories present (zeros included)."""
    counts = {category: 0 for category in CATEGORIES}
    for item in items:
        counts[item["category"]] += 1
    return counts


def gaps_of(counts: Mapping[str, int]) -> List[str]:
    """The evidence gaps as the S08 example states them: no second proband (fewer than two case-level items), no segregation, no functional item."""
    gaps = []
    if counts["case_level"] < 2:
        gaps.append(GAP_SECOND_PROBAND)
    if counts["segregation"] == 0:
        gaps.append(GAP_SEGREGATION)
    if counts["function"] + counts["functional_alteration"] == 0:
        gaps.append(GAP_FUNCTION)
    return gaps


def novelty_checks(gene: str, sources: Sequence[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """For each open resource pin: is the gene absent from its gene-disease links? OMIM is refused by name (S08 section 4.5)."""
    checks = []
    for source in sources:
        if "omim" in str(source.get("resource", "")).lower():
            raise RoutingError("OMIM is never consulted for novelty")
        checks.append({"resource": source["resource"], "pin_id": int(source["pin_id"]), "gene_absent": gene not in set(source.get("genes_with_disease", ()))})
    return checks


def is_nominated(candidate: Mapping[str, Any], items: Sequence[Mapping[str, Any]]) -> bool:
    return candidate.get("s06_verdict") != "implausible" and any(item["category"] == "case_level" for item in items)


def build_dossier(
    candidates: Sequence[Mapping[str, Any]],
    items_by_gene: Mapping[str, Sequence[Mapping[str, Any]]],
    novelty_sources: Sequence[Mapping[str, Any]],
    *,
    novel_at: date,
    pins: Sequence[Mapping[str, Any]] = (),
    cascade_status: str = "ABSTAINED",
    watch_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Build the dossier output, or the exact abstention message of S08 section 5 when no candidate is nominated.

    `novelty_sources` rows: `{resource, pin_id, genes_with_disease}` read from the as-of-`novel_at` pins. Returns a sealed output with `dossier` or `None`.
    """
    checked = {gene: _check_items(items) for gene, items in items_by_gene.items()}
    nominated = [c for c in candidates if is_nominated(c, checked.get(c["gene_symbol"], []))]
    if not nominated:
        n_case_level = sum(1 for c in candidates if any(i["category"] == "case_level" for i in checked.get(c["gene_symbol"], [])))
        abstention = make_abstention("no_nominated_candidate", {"n_candidates": len(candidates), "n_with_case_level_item": n_case_level}, n=len(candidates))
        return seal(envelope("ABSTAINED", cascade_status=cascade_status, abstention=abstention, exports={}, dossier=None, watch_id=watch_id, pins=pins))
    gene = nominated[0]["gene_symbol"]
    items = checked[gene]
    counts = counts_of(items)
    checks = novelty_checks(gene, novelty_sources)
    gaps = gaps_of(counts)
    for check in checks:
        if not check["gene_absent"]:
            gaps.insert(
                0, "Gene is no longer novel in " + DISPLAY.get(check["resource"], check["resource"]) + " at the new pin: the case moves back to S05 reporting."
            )
            break
    dossier = {
        "gene_symbol": gene,
        "label": DOSSIER_LABEL,
        "counts": counts,
        "items": items,
        "novel_at": novel_at.isoformat(),
        "novelty_checks": checks,
        "gaps": gaps,
        "other_nominated": [c["gene_symbol"] for c in nominated[1:]],
    }
    return seal(envelope("ANSWERED", cascade_status=cascade_status, exports={}, dossier=dossier, watch_id=watch_id, pins=pins))


def is_retired(dossier: Mapping[str, Any]) -> bool:
    """A dossier retires when any open resource now links the gene to a disease (a novelty check turned false): the case returns to S05 reporting."""
    return any(not check["gene_absent"] for check in dossier["novelty_checks"])
