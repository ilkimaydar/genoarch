"""Assembly of one S11 result per target (S11 sections 2, 4 and 5; backlog B9 and B13).

`run_s11` takes the case, and for each target the rows a caller has already read (a live client is not built here: a lane that could not be read is passed as
a lane error and is never read as absence). It returns `S11Output` objects that passed the invariants of `models.S11Output` and the scope scan of `scope.py`.

Order of decisions for one target: upstream skip (Step 9 abstained or gave no direction), not applicable (no modality row needs an existing compound),
M0 target resolution (if records are passed), the lanes, the M1 filters and per-compound summaries, direction compatibility, tiers and the floor, then
the abstention code if nothing is listed. The result never lists a compound for an abstained target, never ranks an opposed compound and never lists a
class C field with the share-alike lane off.
"""

from typing import Dict, List, Mapping, Optional, Sequence

from . import actives, mechanism, scope, templates, tiers, vocab
from .abstain import choose_code, s11_abstention
from .models import (
    ApprovedForS14,
    ChemblTargetRecord,
    CompoundRef,
    CompoundRow,
    ContextRow,
    Evidence,
    Excluded,
    Handoff,
    HandoffS12,
    HandoffS14,
    HandoffS15,
    LaneInputs,
    NegativeEvidence,
    ResourcePin,
    RiskLedger,
    RunFlags,
    S11Abstention,
    S11Input,
    S11Output,
    S11Params,
    S11Target,
)
from .targets import resolve_targets


class StageError(Exception):
    """A stage that did not run to a result. `kind` is `failed` or `denied` (A10 events `stage_failed` and `stage_denied`)."""

    kind = "failed"

    def __init__(self, reason: str, message: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.message = message


class StageFailed(StageError):
    """A lane error with nothing else to show: the stage FAILs and a lane error is never read as absence (S11 section 5)."""

    kind = "failed"


class StageDenied(StageError):
    """A resource that cannot be pinned, or an as-of date that cannot be honoured, is refused (S11 section 6: A10 `stage_denied`)."""

    kind = "denied"


def lane_states(params: S11Params, lane_errors: Sequence[str], *, has_signature: bool) -> Dict[str, str]:
    """RAN, OFF_LICENCE, OFF_PARAM or ERROR for each of the four lanes (S11 section 2). An error is recorded only for a lane that was on."""
    states = {
        "open": "RAN",
        "share_alike": "RAN" if params.share_alike_panel else "OFF_LICENCE",
        "graph": "RAN" if params.graph_lane else "OFF_PARAM",
        "signature": "RAN" if (params.signature_lane and has_signature) else "OFF_PARAM",
    }
    # a graph lane that is on and returned no rows has still RAN; only a caller-reported error makes it ERROR
    for lane in lane_errors:
        if states[lane] == "RAN":
            states[lane] = "ERROR"
    return states


def _date_label(inp: S11Input, resources: Sequence[ResourcePin]) -> str:
    if inp.as_of:
        return inp.as_of
    dates = sorted(r.retrieved_utc[:10] for r in resources)
    return dates[-1] if dates else "an unrecorded date"


def _sources_label(resources: Sequence[ResourcePin], params: S11Params) -> str:
    """The measured-activity sources that were searched: pinned resources named chembl, bindingdb, or pubchem when its parameter is on."""
    allowed = {"chembl", "bindingdb"} | ({"pubchem"} if params.pubchem else set())
    names = sorted({r.name for r in resources} & allowed)
    return ", ".join(names) if names else "the sources configured"


def _taint(rows: Sequence[object]) -> bool:
    return any(item.licence_class == "C" for row in rows for item in row.evidence)  # type: ignore[attr-defined]


def _t5_rows(
    inputs: LaneInputs, params: S11Params, need: str, mechs: Mapping[str, object], as_of: Optional[str], already: set, excluded: List[Excluded]
) -> List[CompoundRow]:
    """Display-only repurposing evidence (M4, M5), T5. Present only for lanes that are on. Unscored: no probability field exists for these rows."""
    by_compound: Dict[str, List[Evidence]] = {}
    if params.graph_lane:
        for path in inputs.pathway_paths:
            ref = f"reactome:path:{path.to_protein}:hops={path.hops}:sign={path.sign_agreement}"
            by_compound.setdefault(path.compound, []).append(Evidence(source="reactome", ref=ref, licence_class=path.licence_class, pin=path.pin))
        for pred in inputs.predictions:
            if as_of is not None and pred.kg_cutoff > as_of:
                excluded.append(Excluded(ref=pred.source_ref, compound=pred.compound, why="kg_cutoff_after_asof"))  # S11 section 6: DENIED before the cutoff
                continue
            ref = f"txgnn:{pred.source_ref}:kg_cutoff={pred.kg_cutoff}"
            year = int(pred.kg_cutoff[:4])
            by_compound.setdefault(pred.compound, []).append(Evidence(source="txgnn", ref=ref, year=year, licence_class=pred.licence_class, pin=pred.pin))
    if params.signature_lane:
        for hit in inputs.signature_hits:
            ref = f"signature_reversal:permutation_null_exceeded={str(hit.permutation_null_exceeded).lower()}"
            by_compound.setdefault(hit.compound, []).append(Evidence(source="signature", ref=ref, licence_class=hit.licence_class, pin=hit.pin))
    rows = []
    for compound in sorted(by_compound):
        if compound in already:
            continue  # a compound with measured evidence is listed under its own tier
        mech = mechs.get(compound)
        match = mechanism.direction_match(need, mech.action_type if mech else None)  # type: ignore[attr-defined]
        if match == "opposed":
            excluded.append(Excluded(compound=compound, why="direction_opposed"))
            continue
        evidence = sorted(by_compound[compound], key=lambda e: (e.source, e.ref))
        rows.append(CompoundRow(compound=CompoundRef(parent_chembl=compound), tier="T5", direction_match=match, evidence=evidence))
    return rows


def run_target(
    inp: S11Input,
    target: S11Target,
    inputs: LaneInputs,
    *,
    target_records: Optional[Sequence[ChemblTargetRecord]] = None,
    asof_mode: str = "approximate",
) -> S11Output:
    """One S11 result. Raises StageFailed when a lane errored and nothing else is left to show, StageDenied when the as-of date cannot be honoured."""
    params, as_of = inp.params, inp.as_of
    gene, s09 = target.gene, target.target_assessment
    symbol, uniprot = gene.symbol or gene.ensembl, gene.uniprot or "no accession"
    resources = sorted(inputs.resources, key=lambda r: (r.name, r.version))
    states = lane_states(params, inputs.lane_errors, has_signature=target.signature is not None)
    if as_of is not None and asof_mode == "refused":
        raise StageDenied("stage_denied", "the as-of date cannot be honoured with the pinned sources")
    if as_of is not None and asof_mode not in ("exact", "approximate"):
        raise ValueError("asof_mode must be exact, approximate or refused")
    exactness = "none" if as_of is None else asof_mode
    date_label, sources_label = _date_label(inp, resources), _sources_label(resources, params)
    common = {
        "case_id": inp.case_id,
        "gene_symbol": gene.symbol,
        "notice": templates.TEMPLATES["notices.compound_retrieval"],
        "as_of": as_of,
        "resources": resources,
    }

    def finish(**fields: object) -> S11Output:
        out = S11Output(**common, **fields)  # type: ignore[arg-type]
        scope.assert_clean(out.model_dump(mode="json"))
        return out

    # 1. Upstream skip: S09 abstained, or gave no direction (S11 section 2).
    if s09.decision == "abstain" or s09.handoff.s11.mode == "none" or s09.direction not in vocab.DIRECTIONS:
        off = {lane: "OFF_PARAM" for lane in vocab.LANES}
        # type: ignore[arg-type]
        return finish(decision="abstain", lanes=off, abstentions=[s11_abstention("NO_DIRECTION", symbol=symbol)], run_flags=RunFlags(asof_exactness=exactness))
    need = s09.direction
    # 2. Not applicable: S09's supported modalities need no existing compound (S11 M3).
    if not mechanism.needs_existing_compound(s09.modalities.supported):
        return finish(decision="not_applicable", lanes=states, run_flags=RunFlags(asof_exactness=exactness))  # type: ignore[arg-type]
    # 3. M0: a single-protein target must exist.
    if target_records is not None:
        resolution = resolve_targets(gene, target_records, sources=sources_label, date=date_label)
        if resolution.abstention is not None:
            # type: ignore[arg-type]
            return finish(decision="abstain", lanes=states, abstentions=[resolution.abstention], run_flags=RunFlags(asof_exactness=exactness))
    # 4. Measured actives (M1) and mechanism (M2, M3).
    kept, excluded = actives.filter_rows(inputs.activity_rows, params, share_alike_on=params.share_alike_panel, as_of=as_of)
    mechs = mechanism.mechanisms_by_compound(inputs.mechanisms, share_alike_on=params.share_alike_panel)
    fda = mechanism.fda_by_compound(inputs.drugs_fda)
    grouped: Dict[str, list] = {}
    for item in kept:
        grouped.setdefault(item[0].compound, []).append(item)
    listed: List[CompoundRow] = []
    below: List[CompoundRow] = []
    opposed: List[str] = []
    for compound in sorted(grouped):
        activity, evidence = actives.summarise(grouped[compound], theta=params.theta)
        mech = mechs.get(compound)
        match = mechanism.direction_match(need, mech.action_type if mech else None)
        if match == "opposed":
            excluded.append(Excluded(compound=compound, why="direction_opposed"))
            opposed.append(compound)
            continue
        row = dict(
            compound=CompoundRef(parent_chembl=compound),
            direction_match=match,
            action_type=mech.action_type if mech else None,
            maturity=mechanism.maturity_for(compound, mechs, fda, as_of),
            activity=activity,
            mechanism_flags=mechanism.mechanism_flags([compound], mechs)[compound],
            evidence=evidence,
        )
        if activity.p_noise is not None and activity.p_noise < vocab.FLOOR_STAND_IN:
            below.append(CompoundRow(**row))  # type: ignore[arg-type]
        else:
            listed.append(CompoundRow(tier=tiers.tier_for(match, activity.n_independent_documents), **row))  # type: ignore[arg-type]
    listed.sort(key=tiers.order_key)
    below.sort(key=lambda r: r.compound.parent_chembl)
    # context (T4): mechanism-annotated drugs without passing potency; opposed ones are excluded and named, never listed
    context: List[ContextRow] = []
    measured = set(grouped)
    for compound in sorted(set(mechs) - measured):
        mech = mechs[compound]
        match = mechanism.direction_match(need, mech.action_type)
        if match == "opposed":
            excluded.append(Excluded(compound=compound, why="direction_opposed"))
            continue
        context.append(
            ContextRow(
                compound=CompoundRef(parent_chembl=compound),
                direction_match=match,
                action_type=mech.action_type,
                maturity=mechanism.maturity_for(compound, mechs, fda, as_of),
                flags=mechanism.mechanism_flags([compound], mechs)[compound],
            )
        )
    t5 = _t5_rows(inputs, params, need, mechs, as_of, measured, excluded)
    # 5. Decide.
    errored = [lane for lane, state in states.items() if state == "ERROR"]
    if not kept and errored and not listed:
        raise StageFailed("stage_failed", "a lane could not be read and no other rows remain; a lane error is never read as absence")
    abstentions: List[S11Abstention] = []
    if listed:
        compounds = listed + t5
        decision = "ranked_with_flags" if (errored or any(r.mechanism_flags or (r.activity and r.activity.flags) for r in listed)) else "ranked"
    else:
        compounds = []
        decision = "abstain"
        code = choose_code(share_alike_off=not params.share_alike_panel, any_kept_rows=bool(kept), any_below_floor=bool(below), lane_problem=bool(errored))
        n = {"NO_MEASURED_ACTIVES": len(context), "EVIDENCE_FLOOR_NOT_MET": len(below), "DIRECTION_ALL_OPPOSED": len(opposed)}.get(code)
        values: Dict[str, object] = (
            {} if code == "NOT_ASSESSED_LICENCE" else {"symbol": symbol, "uniprot": uniprot, "sources": sources_label, "date": date_label, "n": n}
        )
        abstentions.append(s11_abstention(code, **values))
        context.extend(ContextRow(compound=r.compound, tier="T5", direction_match=r.direction_match, evidence=r.evidence) for r in t5)
    context.sort(key=lambda r: (r.tier, r.compound.parent_chembl))
    # 6. Typed negative: a closed lane is never reported as absence (S11 section 5).
    if kept:
        status = "PRESENT"
    elif errored:
        status = "NOT_ASSESSED_ERROR"
    elif states["share_alike"] == "OFF_LICENCE":
        status = "NOT_ASSESSED_LICENCE"
    else:
        status = "CONFIRMED_ABSENT"
    negatives = [NegativeEvidence(claim="no_measured_actives", status=status, resources=[r.name for r in resources], as_of=as_of)]  # type: ignore[arg-type]
    if kept and errored:
        # S11 section 5: a lane error is never read as absence; with rows from other lanes the result is ranked_with_flags plus a NOT_ASSESSED_ERROR
        # negative. The claim string is a pick (UNVERIFIED): the spec fixes the status, not the claim name.
        negatives += [
            NegativeEvidence(claim=f"no_measured_actives_{lane}", status="NOT_ASSESSED_ERROR", resources=[r.name for r in resources], as_of=as_of)  # type: ignore[arg-type]
            for lane in errored
        ]
    # 7. Hand-offs (S12 splits by document or assay; S14 identifies approved drugs; S15 gets trial ids as opaque pointers).
    shown = compounds + below
    doc_keys = sorted({e.doc_key for r in shown for e in r.evidence if e.doc_key})
    assay_ids = sorted({row.assay for row, _k, _c in kept if row.compound in {r.compound.parent_chembl for r in shown}})
    approved = sorted({(r.compound.parent_chembl, r.maturity.us.application) for r in list(compounds) + list(context) if r.maturity.us is not None})
    trial_ids = sorted(
        {t for r in list(compounds) + list(context) for t in (mechs[r.compound.parent_chembl].trial_ids if r.compound.parent_chembl in mechs else [])}
    )
    handoff = Handoff(
        s12=HandoffS12(rows_ref=doc_keys, assay_ids=assay_ids, scaffold_keys=[]),
        s14=HandoffS14(approved=[ApprovedForS14(parent_chembl=c, application=a) for c, a in approved]),
        s15=HandoffS15(trial_ids_opaque=trial_ids),
    )
    taint = _taint(list(compounds) + list(below) + list(context))
    flags = RunFlags(licence_taint=taint, asof_exactness=exactness)  # type: ignore[arg-type]
    stats = {"rows_in": len(inputs.activity_rows), "rows_kept": len(kept), "duplicate_rows_collapsed": actives.collapsed_row_count(kept)}
    return finish(
        decision=decision,
        lanes=states,
        compounds=compounds,
        below_floor=below,
        excluded=sorted(excluded, key=lambda e: (e.compound or "", e.ref or "", e.why)),
        context=context,
        negative_evidence=negatives,
        abstentions=abstentions,
        run_flags=flags,
        risk_ledger=RiskLedger(guarantee="none", stratum=None, n_cal=0, lambda_hat=None, alpha_spent=None),
        handoff=handoff,
        stats=stats,
        watermark=vocab.SHARE_ALIKE_WATERMARK if params.share_alike_panel else None,
    )


def run_s11(
    inp: S11Input,
    lane_inputs: Mapping[str, LaneInputs],
    *,
    target_records: Optional[Mapping[str, Sequence[ChemblTargetRecord]]] = None,
    asof_mode: str = "approximate",
) -> List[S11Output]:
    """One result per target, keyed by the gene's Ensembl id in `lane_inputs`. A target without inputs is an error, not an empty lane."""
    results = []
    for target in inp.targets:
        key = target.gene.ensembl
        if key not in lane_inputs:
            raise KeyError(f"no lane inputs for target {key}")
        records = None if target_records is None else target_records.get(key)
        results.append(run_target(inp, target, lane_inputs[key], target_records=records, asof_mode=asof_mode))
    return results
