"""The Step 10 pipeline on supplied evidence: `run_s10` (backlog tasks 3, 4, 9, 10 and 12 composed), research use only.

Order, as in the spec: domain check, reference-residue check, structure selection (experimental first), structural confidence (C1) and the structure
gate, observed, curated and detector sites, site calibration (C2, only for runs that passed C1: the selection-aware order of backlog task 10), the
site gate, provenance. Every stop names its reason and the evidence that would resolve it, and no stop is ever turned into a positive result.

`S10Result.output` is the spec's `S10Output`; `trace` holds what the contract has no field for (window sizes, per-residue C1 numbers, the ranked
candidates, notes), as plain JSON-ready data.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from .calibration import Calibrator, CalibratorRegistry
from .confidence import C1Result, compute_c1
from .config import DEFAULT_CONFIG, SPEC_NAME, S10Config
from .contract import Confidence, Gate, Provenance, ResidueContext, S10Input, S10Output, Site, StructureRecord
from .evidence import S10Evidence
from .gate import OUT_OF_DOMAIN, make_gate, passed_gate, structure_label, variant_label
from .provenance import build_provenance, sequence_digest
from .select import Choice, Selection, query_positions, select_structure
from .sites import SiteDraft, curated_sites, detector_sites, observed_ligand_sites, rank_sites, reaches_threshold

FLAG_ORDER = [
    "short_sequence",
    "low_plddt_band",
    "disordered_region",
    "no_ligands_modelled",
    "engineered_mutation_near_site",
    "isoform_numbering",
    "asof_approximate",
]
PREDICTOR_KEYS = {"afdb": "alphafold_db"}  # the curve key a C1 artefact uses for each model source


@dataclass(frozen=True)
class S10Result:
    output: S10Output
    trace: dict[str, Any]
    calibrators_used: tuple[Calibrator, ...] = field(default_factory=tuple)


def _find_c2(registry: CalibratorRegistry, detectors: Sequence[str]) -> Calibrator | None:
    """The first site calibrator (by id) that has a curve for every detector present; None when there is none."""
    for cal_id in registry.ids():
        item = registry.get(cal_id)
        if item is not None and item.estimand == "p_true_ligand_site" and all(d in item.curves for d in detectors):
            return item
    return None


def _contexts(choice: Choice, inp: S10Input) -> list[ResidueContext]:
    """One `ResidueContext` per residue of interest; positions were checked during selection, so every row exists."""
    out = []
    for q in inp.residues:
        if choice.source == "pdb":
            row = next(r for r in choice.candidate.mapping if r.uniprot_position == q.position)
            out.append(ResidueContext(position=q.position, ref_aa=q.ref_aa, model_aa=row.structure_aa, ref_matches=True, observed=True))
        else:
            atom = choice.table.by_position()[q.position]
            out.append(ResidueContext(position=q.position, ref_aa=q.ref_aa, model_aa=atom.aa, ref_matches=True, plddt=atom.plddt))
    return out


def _flags(*groups: Sequence[str]) -> list[str]:
    merged = {f for g in groups for f in g}
    return [f for f in FLAG_ORDER if f in merged]


def run_s10(inp: S10Input, ev: S10Evidence, registry: CalibratorRegistry | None = None, cfg: S10Config = DEFAULT_CONFIG) -> S10Result:
    """Run Step 10 on supplied evidence. Raises ValueError when the evidence is for another protein than the input names (a caller error)."""
    registry = registry if registry is not None else CalibratorRegistry()
    if ev.uniprot.accession.partition("-")[0] != inp.target.uniprot.partition("-")[0]:
        raise ValueError("the evidence holds a different UniProt accession than the input names")
    gene = ev.uniprot.gene_symbol or inp.target.uniprot
    subject = f"{gene} {variant_label(inp.residues)}".strip()
    positions = query_positions(inp.residues)
    digest = sequence_digest(ev.uniprot.sequence)
    trace: dict[str, Any] = {"spec": SPEC_NAME, "subject": subject, "residues_of_interest": positions, "notes": []}

    def finish(
        selection: Selection, structure: StructureRecord | None, sites: list[Site], gate: Gate, extra_flags: Sequence[str] = (), used: Sequence[Calibrator] = ()
    ) -> S10Result:
        prov: Provenance = build_provenance(inp, ev, selection, sites, extra_flags)
        trace["rejected"] = list(selection.rejected)
        trace["calibrators"] = [c.calibration_id for c in used]
        return S10Result(S10Output(structure=structure, sites=sites, gate=gate, provenance=prov), trace, tuple(used))

    def stop(
        code: str,
        selection: Selection,
        structure: StructureRecord | None = None,
        label: str = "the supplied candidates",
        p: float | None = None,
        p_lower: float | None = None,
        window: tuple[int | None, int | None] = (None, None),
        sites: list[Site] | None = None,
        extra_flags: Sequence[str] = (),
        used: Sequence[Calibrator] = (),
        floor: float | None = None,
        calibration_id: str | None = None,
    ) -> S10Result:
        gate = make_gate(
            code,
            subject=subject,
            query=inp.residues,
            accession=inp.target.uniprot,
            structure=label,
            p=p,
            p_lower=p_lower,
            alpha=inp.alpha,
            window=window,
            floor=floor,
            calibration_id=calibration_id,
        )
        return finish(selection, structure, sites or [], gate, extra_flags, used)

    empty = Selection(chosen=None, rejected=[], mismatch_seen=False)
    # 0. Domain (spec section 5): human, a protein of at least 16 residues, and the caller's own sequence is not accepted before decision D9.
    own_sequence = inp.target.sequence_sha256 is not None and inp.target.sequence_sha256 != digest
    if inp.target.taxid != cfg.human_taxid or ev.uniprot.taxid != cfg.human_taxid or len(ev.uniprot.sequence) < cfg.min_domain_residues or own_sequence:
        return stop(OUT_OF_DOMAIN, empty)
    # 1. Numbering is checked against the reference sequence, never assumed (spec section 4, step 1).
    bad = [q.position for q in inp.residues if q.position > len(ev.uniprot.sequence) or ev.uniprot.sequence[q.position - 1] != q.ref_aa]
    if bad:
        trace["notes"].append(f"reference sequence disagrees with the query at {bad}")
        return stop("variant_residue_mismatch", empty)
    # 2. Retrieval first: experimental, then the model, then (never here) a prediction.
    selection = select_structure(inp, ev, cfg)
    trace["ranked"] = [{"entry_id": c.entry_id, "tier": c.tier, "notes": list(c.notes)} for c in selection.ranked]
    chosen = selection.chosen
    if chosen is None:
        return stop(selection.stop_code or "no_structure", selection)
    # 3. Structural confidence and the structure gate.
    contexts = _contexts(chosen, inp)
    used: list[Calibrator] = []
    if chosen.tier.startswith("E"):
        confidence = Confidence(estimand="experimental_observed", flags=_flags(chosen.flags))
        c1: C1Result | None = None
    else:
        predictor = PREDICTOR_KEYS.get(chosen.source, f"user_upload:{inp.user_structure.origin if inp.user_structure else 'unknown'}")
        calibrator = registry.find("p_local_lddt_ge_tau", predictor)
        interest = positions or sorted({r for pk in ev.pockets if pk.origin == "detector" for r in pk.residues if r in chosen.table.by_position()})
        c1 = compute_c1(chosen.table, interest, calibrator, predictor, inp.alpha, cfg, chosen.uniprot_range[1] - chosen.uniprot_range[0] + 1)
        if calibrator is not None:
            used.append(calibrator)
        trace["c1"] = [r.as_dict() for r in c1.residues]
        trace["notes"].extend(c1.notes)
        flags = _flags(c1.flags, chosen.flags, ["no_ligands_modelled"], ["asof_approximate"] if chosen.model_postdates_asof else [])
        confidence = Confidence(
            estimand="p_local_lddt_ge_tau",
            tau=calibrator.tau if calibrator else None,
            p=c1.p,
            p_lower=c1.p_lower,
            calibration_id=c1.calibration_id,
            flags=flags,
        )
    structure = StructureRecord(
        source=chosen.source,
        entry_id=chosen.entry_id,
        tier=chosen.tier,
        method=chosen.method,
        resolution_A=chosen.resolution_A,
        released=chosen.released,
        uniprot_range=chosen.uniprot_range,
        observed_fraction=chosen.observed_fraction,
        confidence=confidence,
        residues=contexts,
        rejected=list(selection.rejected),
    )
    label = structure_label(chosen.source, chosen.entry_id)
    if c1 is not None:
        threshold = round(1 - inp.alpha, 12)
        unreliable = c1.disordered or c1.p_lower is None or c1.p_lower < threshold
        if unreliable:
            code = "disordered_region" if (c1.p_lower is None and c1.disordered) else "low_structural_confidence"
            # when the bound meets the budget, the pLDDT floor alone stops the run and the message says so (VER16-24)
            floor = cfg.disorder_plddt if (c1.disordered and c1.p_lower is not None and c1.p_lower >= threshold) else None
            return stop(
                code, selection, structure, label, c1.p, c1.p_lower, (c1.window_start, c1.window_end), used=used, floor=floor, calibration_id=c1.calibration_id
            )
    # 4. Sites. C2 is applied only here, to runs that passed C1 (selection-aware order, backlog task 10).
    obs, obs_notes = observed_ligand_sites(ev.ligand_contacts, ev.ligand_exclusion, inp.knowledge_asof, cfg.min_shared_residues)
    anchors: list[SiteDraft] = obs + curated_sites(ev.curated_features)
    detectors = sorted({p.detector for p in ev.pockets if p.origin == "detector"})
    c2 = _find_c2(registry, detectors) if detectors else None
    drafts, det_notes = detector_sites(ev.pockets, anchors, c2, chosen.tier, inp.alpha, cfg.min_shared_residues)
    if c2 is not None and any(d.calibration_id for d in drafts):
        used.append(c2)
    trace["notes"].extend(obs_notes + det_notes)
    sites = rank_sites(drafts, positions)
    contexts = [ctx.model_copy(update={"in_site_ranks": [s.rank for s in sites if ctx.position in s.residues]}) for ctx in contexts]
    structure = structure.model_copy(update={"residues": contexts})
    extra: list[str] = []
    if not ev.pockets:
        extra.append("detectors_not_run")
        trace["notes"].append("no pocket records were supplied: the detectors did not run, so detector sites are unresolved (never read this as no site)")
    if not sites or not any(reaches_threshold(s, inp.alpha) for s in sites):
        site_id = next((s.calibration_id for s in sites if s.calibration_id), None)  # the word "calibrated" needs a named site calibrator (SCOPE03-003)
        return stop(
            "no_site_above_threshold", selection, structure, label, sites=sites, window=(None, None), extra_flags=extra, used=used, calibration_id=site_id
        )
    return finish(selection, structure, sites, passed_gate(), extra, used)
