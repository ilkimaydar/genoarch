"""Negative-evidence engine (backlog B5): typed, scoped findings for the seven claims of S09 section 4. Missing evidence is never a negative.

A claim is CONFIRMED_ABSENT only when every authoritative resource for it answered, the pin is recorded, the coverage is confirmed and nothing
contradicts it. A contradiction is CONFLICT (an empty probe list beside approved-drug flags). A failed or empty response is NOT_ASSESSED_ERROR, a switched-off
class C resource is NOT_ASSESSED_LICENCE, an empty `safetyLiabilities` list is NOT_ASSESSABLE ("no information", not "safe"). Claims that rest on class C
resources never reach the verdict: while the share-alike panel is off they read NOT_ASSESSED_LICENCE, and when it is on their findings live in the panel only.

`REGISTRY` lists the authoritative resources per claim; it is my reading of S09 section 4 (UNVERIFIED where a resource is not named there).
"""

from __future__ import annotations

from typing import Any, Sequence

from .models import OpenTargetsSlice, Upstream
from .vocab import CLASS_C_CLAIMS, MODALITY_FAMILY

REGISTRY: dict[str, dict[str, Any]] = {
    "no_chemical_probe": {"class": "C", "resources": ["Open Targets chemicalProbes (Probes and Drugs derived)"]},
    "no_experimental_structure": {"class": "A", "resources": ["S10 structure_resolve"]},
    "not_expressed_in_affected_tissue": {"class": "A", "resources": ["S06 expression_evidence"]},
    "no_mouse_phenotype_or_ortholog": {
        "class": "A",
        "resources": ["Open Targets evidences (mouse model rows)", "ortholog resource (not in the S09 query set)"],
    },
    "no_clinical_precedent": {"class": "C", "resources": ["Open Targets clinical precedence (ChEMBL derived)"]},
    "no_tractability_for_modality": {"class": "A", "resources": ["Open Targets tractability"]},
    "no_safety_data": {"class": "A", "resources": ["Open Targets safetyLiabilities"]},
}
STRUCTURE_DEPENDENT_ROWS = ("total_reduction", "potentiate_correct_readthrough")  # rows whose compound search reads a structure (my pick)
PIN_MISSING = (None, "", "UNPINNED")
TRACTABILITY_ROWS = {"total_reduction": ("small_molecule", "antibody", "protac"), "potentiate_correct_readthrough": ("small_molecule",)}


def _entry(
    claim: str,
    status: str,
    as_of: str,
    consequence: str,
    resources: list[dict[str, str]],
    *,
    affects: Sequence[str] = (),
    note: str | None = None,
    tissue: str | None = None,
) -> dict[str, Any]:
    scope: dict[str, Any] = {"resources": resources}
    if tissue is not None:
        scope["tissue"] = tissue
    entry: dict[str, Any] = {"claim": claim, "status": status, "as_of": as_of, "consequence": consequence, "affects": list(affects), "scope": scope}
    if note:
        entry["note"] = note
    return entry


def _ot_unusable(ot: OpenTargetsSlice | None) -> str | None:
    """NOT_ASSESSED_ERROR for a failed or empty response, NOT_ASSESSABLE when no slice was supplied at all, else None."""
    if ot is None:
        return "NOT_ASSESSABLE"
    return None if ot.status == "ok" else "NOT_ASSESSED_ERROR"


def evaluate_claims(
    *, ot: OpenTargetsSlice | None, upstream: Upstream | None, tissues: Sequence[str], considered: Sequence[str], as_of: str, share_alike_panel: bool
) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    """All negative-evidence findings for one target, plus the share-alike panel (None while it is off).

    `considered` are the table rows no class blocks (the rows a finding can affect). Findings that depend on class C are returned in the panel only.
    """
    pin = ot.version if ot is not None and ot.version not in PIN_MISSING else None
    ot_res = [{"name": "Open Targets Platform GraphQL", "pin": pin or "UNPINNED"}]
    out: list[dict[str, Any]] = []
    rows = [r for r in considered]

    # -- no_experimental_structure (S10, with the Open Targets cross-reference as a fallback that can only show presence)
    s10 = upstream.s10_structure if upstream else None
    affects = [r for r in STRUCTURE_DEPENDENT_ROWS if r in rows]
    if s10 is not None and s10.n_experimental is not None:
        res = [{"name": "S10 structure_resolve", "pin": s10.pin or "UNPINNED"}]
        if s10.n_experimental > 0:
            out.append(_entry("no_experimental_structure", "PRESENT", as_of, "info", res, note="An experimental entry exists."))
        elif s10.pin in PIN_MISSING:
            out.append(_entry("no_experimental_structure", "NOT_ASSESSABLE", as_of, "info", res, note="No pin recorded for the structure resolver."))
        else:
            plural = "" if (s10.n_predicted or 0) == 1 else "s"
            out.append(
                _entry(
                    "no_experimental_structure",
                    "CONFIRMED_ABSENT",
                    as_of,
                    "flag",
                    res,
                    affects=affects,
                    note=f"No experimental entry; {s10.n_predicted or 0} predicted model{plural}.",
                )
            )
    elif ot is not None and ot.status == "ok" and (ot.pdb_xrefs or 0) > 0:
        out.append(_entry("no_experimental_structure", "PRESENT", as_of, "info", ot_res, note="A PDB cross-reference exists (fallback)."))
    else:
        out.append(_entry("no_experimental_structure", "NOT_ASSESSABLE", as_of, "info", [], note="No structure resolver output was supplied."))

    # -- not_expressed_in_affected_tissue (S06; a tissue the data do not cover is NOT_ASSESSABLE, never absent)
    s06 = {e.uberon: e for e in (upstream.s06_expression or [])} if upstream else {}
    if not tissues:
        out.append(_entry("not_expressed_in_affected_tissue", "NOT_ASSESSABLE", as_of, "info", [], note="No affected tissue was given."))
    for tissue in tissues:
        e = s06.get(tissue)
        res = [{"name": "S06 expression_evidence", "pin": (e.source if e and e.source else "UNPINNED")}]
        if e is None or not e.covered or e.median_tpm is None:
            out.append(
                _entry(
                    "not_expressed_in_affected_tissue",
                    "NOT_ASSESSABLE",
                    as_of,
                    "info",
                    res,
                    tissue=tissue,
                    note="The tissue is not covered by the expression data.",
                )
            )
        elif e.median_tpm > 0:
            out.append(_entry("not_expressed_in_affected_tissue", "PRESENT", as_of, "info", res, tissue=tissue))
        elif e.source in PIN_MISSING:
            out.append(_entry("not_expressed_in_affected_tissue", "NOT_ASSESSABLE", as_of, "info", res, tissue=tissue, note="No pin recorded."))
        else:
            out.append(_entry("not_expressed_in_affected_tissue", "CONFIRMED_ABSENT", as_of, "flag", res, tissue=tissue, affects=rows))

    # -- no_mouse_phenotype_or_ortholog (a mouse row proves presence; the ortholog resource is not queried, so absence cannot be confirmed)
    unusable = _ot_unusable(ot)
    if unusable == "NOT_ASSESSED_ERROR":
        out.append(_entry("no_mouse_phenotype_or_ortholog", unusable, as_of, "info", ot_res))
    elif ot is not None and any(r.datasource == "impc" or r.species == "mouse" for r in ot.evidence_rows):
        out.append(_entry("no_mouse_phenotype_or_ortholog", "PRESENT", as_of, "info", ot_res))
    else:
        out.append(
            _entry(
                "no_mouse_phenotype_or_ortholog",
                "NOT_ASSESSABLE",
                as_of,
                "info",
                ot_res if ot is not None else [],
                note="Absence needs the ortholog resource, which is not in the S09 query set.",
            )
        )

    # -- no_tractability_for_modality (one finding per considered row; only reduction and potentiation have a public score)
    for row in rows:
        buckets = TRACTABILITY_ROWS.get(row)
        if buckets is None:
            out.append(
                _entry(
                    "no_tractability_for_modality",
                    "NOT_ASSESSABLE",
                    as_of,
                    "info",
                    ot_res if ot is not None else [],
                    affects=[row],
                    note=f"No public resource scores tractability for {MODALITY_FAMILY[row].replace('_', ' ')} modalities.",
                )
            )
            continue
        if unusable is not None:
            out.append(_entry("no_tractability_for_modality", unusable, as_of, "info", ot_res if ot is not None else [], affects=[row]))
            continue
        assert ot is not None
        values = [getattr(ot.tractability, b) for b in buckets] if ot.tractability is not None else [None]
        flags = ot.tractability_flags
        contradicted = bool(flags and (flags.approved_drug or flags.high_quality_ligand))
        if any(v is True for v in values):
            out.append(_entry("no_tractability_for_modality", "PRESENT", as_of, "info", ot_res, affects=[row]))
        elif all(v is False for v in values) and contradicted:
            out.append(
                _entry(
                    "no_tractability_for_modality",
                    "CONFLICT",
                    as_of,
                    "flag",
                    ot_res,
                    affects=[row],
                    note="Buckets are false but an approved-drug or high-quality-ligand flag is set.",
                )
            )
        elif all(v is False for v in values) and pin is not None:
            out.append(_entry("no_tractability_for_modality", "CONFIRMED_ABSENT", as_of, "flag", ot_res, affects=[row]))
        else:
            out.append(
                _entry(
                    "no_tractability_for_modality",
                    "NOT_ASSESSABLE",
                    as_of,
                    "info",
                    ot_res,
                    affects=[row],
                    note="The tractability buckets are unknown or the pin is missing.",
                )
            )

    # -- no_safety_data (an empty list is no information, never "safe")
    reduction = [r for r in ("total_reduction", "allele_selective_reduction") if r in rows]
    if unusable == "NOT_ASSESSED_ERROR":
        out.append(_entry("no_safety_data", unusable, as_of, "flag", ot_res, affects=reduction))
    elif ot is None or ot.safety_liabilities is None:
        out.append(
            _entry(
                "no_safety_data",
                "NOT_ASSESSABLE",
                as_of,
                "flag",
                ot_res if ot is not None else [],
                affects=reduction,
                note="Safety liabilities were not returned.",
            )
        )
    elif ot.safety_liabilities:
        out.append(_entry("no_safety_data", "PRESENT", as_of, "flag", ot_res, affects=reduction))
    else:
        out.append(
            _entry("no_safety_data", "NOT_ASSESSABLE", as_of, "flag", ot_res, affects=reduction, note="Empty list is no information, not evidence of safety.")
        )

    # -- class C claims: licence first. They never enter the verdict; with the panel on they are assessed inside it.
    panel_claims: list[dict[str, Any]] = []
    for claim in ("no_chemical_probe", "no_clinical_precedent"):
        assert claim in CLASS_C_CLAIMS
        if not share_alike_panel:
            out.append(_entry(claim, "NOT_ASSESSED_LICENCE", as_of, "info", [], note="Class C resource; the share-alike panel is off (owner decision D1)."))
            continue
        out.append(_entry(claim, "NOT_ASSESSED_LICENCE", as_of, "info", [], note="Assessed in the share-alike panel only; excluded from the verdict."))
        panel_claims.append(_class_c_finding(claim, ot, as_of, ot_res, pin))
    panel = None
    if share_alike_panel:
        panel = {"licence_class": "C", "excluded_from_verdict": True, "claims": panel_claims}
    order = {c: i for i, c in enumerate(REGISTRY)}
    out.sort(key=lambda e: (order[e["claim"]], e["scope"].get("tissue", ""), ",".join(e["affects"])))
    return out, panel


def _class_c_finding(claim: str, ot: OpenTargetsSlice | None, as_of: str, ot_res: list[dict[str, str]], pin: str | None) -> dict[str, Any]:
    unusable = _ot_unusable(ot)
    if unusable is not None:
        return _entry(claim, unusable, as_of, "info", ot_res if ot is not None else [])
    assert ot is not None
    if claim == "no_chemical_probe":
        if ot.chemical_probes is None:
            return _entry(claim, "NOT_ASSESSABLE", as_of, "info", ot_res, note="Probes were not returned.")
        if ot.chemical_probes:
            return _entry(claim, "PRESENT", as_of, "info", ot_res)
        flags = ot.tractability_flags
        if flags and (flags.approved_drug or flags.high_quality_ligand):
            return _entry(claim, "CONFLICT", as_of, "info", ot_res, note="An empty probe list beside approved-drug or high-quality-ligand flags.")
        return _entry(claim, "CONFIRMED_ABSENT" if pin else "NOT_ASSESSABLE", as_of, "info", ot_res)
    if ot.clinical_precedent is None:
        return _entry(claim, "NOT_ASSESSABLE", as_of, "info", ot_res)
    if ot.clinical_precedent:
        return _entry(claim, "PRESENT", as_of, "info", ot_res)
    return _entry(claim, "CONFIRMED_ABSENT" if pin else "NOT_ASSESSABLE", as_of, "info", ot_res)


def has_flag(findings: Sequence[dict[str, Any]]) -> bool:
    """True when a finding asks the reader to take care: a `flag` consequence that is not a plain presence of benign data, or any CONFLICT."""
    return any(
        f["status"] == "CONFLICT" or (f["consequence"] == "flag" and f["status"] != "PRESENT") or (f["claim"] == "no_safety_data" and f["status"] == "PRESENT")
        for f in findings
    )
