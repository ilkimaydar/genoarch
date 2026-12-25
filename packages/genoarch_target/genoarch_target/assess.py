"""Target assessment: the orchestrator for S09 and the sub-steps 9a to 9d (backlog B1, B2, B5, B10, B13; SB9-04).

Order per target (SB9 section 2): gene mapping, the 9d gate, the S09 mechanism set, 9a, the two 9b facts, the S09 modality table, 9c, negative
evidence, decision.
The result is research triage: it never recommends a therapy, a dose or a compound, and it abstains with a reason instead of guessing. Missing evidence is
typed as missing (NOT_ASSESSABLE, NOT_ASSESSED_ERROR, NOT_ASSESSED_LICENCE), never as negative. Nothing here reads a clock, the network or an environment
variable: the caller passes `run_utc`, the as-of date and every slice of evidence.

`assess_target` returns a `TargetAssessment`; `assess_case` runs every target of an `S09Input`. With `SubstepInputs.enabled == ()` the call is S09
alone, which is the
baseline for the additivity test (SB9 A1): 9a adds a block and changes nothing else; 9b sets only two facts; 9c writes only its block; only 9d can change the
decision, and only to abstain.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping

from . import contract
from .mechanism import MechanismResult, infer_mechanism
from .messages import s09_abstention, validity_abstention
from .modality import considered_rows, fit
from .models import CaseBundle, OpenTargetsSlice, Params, S09Input, SubstepInputs, Target, Tier3Input
from .negative import evaluate_claims, has_flag
from .panels import constraint_panel, derive_facts, essentiality_panel, expression_panel, safety_flags, structure_panel, tractability_panel
from .resources import resource
from .s9a_sensitivity import build_mechanism_map, find_gene, sens
from .s9b_reach import ReachRuleTable, build_reach_map, facts_9b, reach_cells
from .s9c_criteria import CriteriaTable, apply_assessor_record, build_oligo_criteria
from .s9d_gate import build_validity_gate
from .vocab import NOTICE


@dataclass
class TargetAssessment:
    """One target's `output` (S09Output with the SB9 blocks), the audit events, and notes for the person running it (not part of the output)."""

    output: dict[str, Any]
    audit_events: list[dict[str, str]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def abstained(self) -> bool:
        return self.output["decision"] == "abstain"


def _gene_block(target: Target) -> dict[str, Any]:
    block: dict[str, Any] = {"ensembl": target.gene.ensembl}
    if target.gene.symbol:
        block["symbol"] = target.gene.symbol
    if target.gene.hgnc:
        block["hgnc"] = target.gene.hgnc
    return block


def _resources(ot: OpenTargetsSlice | None, sub: SubstepInputs, run_utc: str, gate_ran: bool, reach_ran: bool) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    if ot is not None and ot.status == "ok":
        out.append(resource("Open Targets Platform GraphQL", ot.version, ot.released, ot.endpoint, ot.retrieved_utc or run_utc, "A"))
    if sub.s4c is not None:
        dosage, gencc = sub.s4c.resources.dosage, sub.s4c.resources.gencc
        if dosage is not None:
            out.append(resource("ClinGen dosage snapshot (via 4c)", dosage.pin, dosage.last_modified, "S20-07 weekly archive, read through 4c", run_utc, "D"))
        if gencc is not None and gate_ran:
            out.append(resource("GenCC pin (via 4c)", gencc.pin, gencc.last_modified, "SB3 4c pinned file", run_utc, "A"))
    if reach_ran and sub.mane_pin:
        out.append(
            resource("MANE Select annotation pin (SF5)", sub.mane_pin.get("version"), sub.mane_pin.get("released"), "SF5 pinned annotation", run_utc, "A")
        )
    return out


def _handoff(direction: str, blocked: list[str], abstained: bool) -> dict[str, Any]:
    if abstained:
        return {"s11": {"mode": "none", "direction": "undetermined", "blocked_rows": []}}
    return {"s11": {"mode": "direction_conditioned", "direction": direction, "blocked_rows": list(blocked)}}


def _ledger(res: MechanismResult | None, ot: OpenTargetsSlice | None, stratum: str | None = None) -> dict[str, Any]:
    degraded = ot is not None and ot.status != "ok"
    guarantee = "none" if (res is None or degraded) else res.guarantee
    keep_cal = guarantee == "class_conditional"
    return {
        "stage": "S09",
        "guarantee": guarantee,
        "stratum": stratum or (res.stratum if res else "no_evidence"),
        "n_cal": res.n_cal if (res is not None and keep_cal) else None,
        "q_hat": res.q_hat if (res is not None and keep_cal) else None,
        "alpha_spent": res.alpha_spent if (res is not None and keep_cal) else None,
    }


def _abstain(
    *,
    case_id: str,
    target: Target,
    abstention: dict[str, Any],
    res: MechanismResult | None,
    ot: OpenTargetsSlice | None,
    upstream_panels: dict[str, Any],
    neg: list[dict[str, Any]],
    panel: dict[str, Any] | None,
    resources: list[dict[str, Any]],
    ledger: dict[str, Any],
    gate_block: dict[str, Any] | None,
) -> dict[str, Any]:
    out: dict[str, Any] = {
        "notice": NOTICE,
        "case_id": case_id,
        "target": {"gene": _gene_block(target), "disease": {"id": target.disease.id}},
        "decision": "abstain",
        "direction": "undetermined",
        "mechanism": res.block() if res is not None else {"set": [], "tier": None, "evidence": [], "consistency": []},
        "modalities": {"supported": [], "conditional": [], "not_applicable": [], "blocked": [], "not_offered": [], "facts": {}},
        "panels": {"context_only": True, **upstream_panels},
        "negative_evidence": neg,
        "abstentions": [abstention],
        "resources": resources,
        "risk_ledger": ledger,
        "handoff": _handoff("undetermined", [], True),
    }
    if panel is not None:
        out["share_alike_panel"] = panel
    if gate_block is not None:
        out["validity_gate"] = gate_block
    return out


def assess_target(
    target: Target,
    *,
    case_id: str,
    alpha: float,
    params: Params,
    as_of: str,
    run_utc: str,
    ot: OpenTargetsSlice | None = None,
    tier3: Tier3Input | None = None,
    sub: SubstepInputs | None = None,
    gene_mapping: str = "ok",
    novel_gene: bool = False,
) -> TargetAssessment:
    """Assess one gene and disease pair. See the module docstring. `gene_mapping` is the verdict of an id resolver outside this package
    ("ok", "ambiguous" or "retired"); anything but "ok" abstains with AMBIGUOUS_GENE_MAPPING and 9d does not run (SB9 section 7)."""
    sub = sub or SubstepInputs(enabled=())
    enabled = set(sub.enabled)
    tol = params.loeuf_tolerance_min
    gene_ids = [target.gene.hgnc, target.gene.ensembl]
    symbol = target.gene.symbol or target.gene.ensembl
    disease = target.disease.label or target.disease.id
    variants, tissues, upstream = target.variants, list(target.affected_tissues), target.upstream
    constraint = constraint_panel(ot, tol)
    context = {
        "constraint": constraint,
        "essentiality": essentiality_panel(ot),
        "expression": expression_panel(upstream, tissues),
        "structure": structure_panel(upstream, ot),
    }
    notes: list[str] = []
    empty_neg, panel = evaluate_claims(ot=ot, upstream=upstream, tissues=tissues, considered=[], as_of=as_of, share_alike_panel=params.share_alike_panel)
    record = find_gene(sub.s4c, gene_ids)
    hi_score = record.dosage.hi if (record is not None and record.dosage is not None) else None
    dosage_pin = sub.s4c.resources.dosage.pin if (sub.s4c is not None and sub.s4c.resources.dosage is not None) else None
    dosage_date = record.dosage.date_last_evaluated if (record is not None and record.dosage is not None) else None

    # 1. gene mapping
    if gene_mapping != "ok":
        ab = s09_abstention("AMBIGUOUS_GENE_MAPPING", symbol=symbol, disease=disease)
        out = _abstain(
            case_id=case_id,
            target=target,
            abstention=ab,
            res=None,
            ot=ot,
            upstream_panels=context,
            neg=empty_neg,
            panel=panel,
            resources=_resources(ot, sub, run_utc, False, False),
            ledger=_ledger(None, ot, "gene_mapping"),
            gate_block=None,
        )
        contract.assert_valid(out)
        return TargetAssessment(out, [], [f"gene mapping reported {gene_mapping}; no other step ran"])

    # 2. the 9d gate (a hold or a refusal ends the assessment as an abstention; S10 still runs, S11 and S12 are skipped upstream)
    gate_block: dict[str, Any] | None = None
    if "9d" in enabled:
        gate = build_validity_gate(s4c=sub.s4c, gene_ids=gene_ids, disease_id=target.disease.id, asof_mode=sub.asof_mode, as_of=as_of)
        gate_block = gate.block
        if gate.code is not None:
            ab = validity_abstention(gate.code, gene=symbol, disease=disease, **gate.fields)
            stratum = "gate_not_replayable" if gate.code == "S09D-NOT_REPLAYABLE" else "gate_hold"
            out = _abstain(
                case_id=case_id,
                target=target,
                abstention=ab,
                res=None,
                ot=ot,
                upstream_panels=context,
                neg=empty_neg,
                panel=panel,
                resources=_resources(ot, sub, run_utc, True, False),
                ledger=_ledger(None, ot, stratum),
                gate_block=gate_block,
            )
            contract.assert_valid(out)
            return TargetAssessment(out, [], [f"9d gate: {gate.block['gate']}; 9a, 9b and 9c blocks are not built"])

    # 3. the mechanism set
    rows = [r if r.pin else r.model_copy(update={"pin": f"OT {ot.version}"}) for r in (ot.evidence_rows if (ot is not None and ot.status == "ok") else [])]
    res = infer_mechanism(
        variants, target.moi, rows, alpha=alpha, hi_score=hi_score, dosage_pin=dosage_pin, dosage_date=dosage_date, tier3=tier3, novel_gene=novel_gene
    )
    if res.code is not None:
        classes = res.mech_set or sorted({c for e in res.evidence if e["used"] for c in e["asserted"]})
        ab = s09_abstention(res.code, symbol=symbol, disease=disease, classes=classes)
        out = _abstain(
            case_id=case_id,
            target=target,
            abstention=ab,
            res=res,
            ot=ot,
            upstream_panels=context,
            neg=empty_neg,
            panel=panel,
            resources=_resources(ot, sub, run_utc, "9d" in enabled, False),
            ledger=_ledger(res, ot),
            gate_block=gate_block,
        )
        contract.assert_valid(out)
        return TargetAssessment(out, [], res.notes + [f"mechanism step abstained: {res.code}"])

    # 4 to 6. 9b facts, the S09 table, 9a annotations
    considered = considered_rows(res.mech_set)
    facts = derive_facts(variants, ot, upstream, tol)
    reach_table = ReachRuleTable.model_validate(sub.reach_rules) if sub.reach_rules else None
    expression = {e.uberon: e for e in (upstream.s06_expression or [])} if upstream else {}
    if "9b" in enabled and tissues:
        cells = reach_cells(considered, tissues, reach_table, target.cds_length_nt, params.vector_capacity_nt, expression)
        facts.update(facts_9b(cells, reach_table, target.cds_length_nt, params.vector_capacity_nt))
    elif "9b" in enabled:
        facts.update(facts_9b([], reach_table, target.cds_length_nt, params.vector_capacity_nt))
    result = fit(res.mech_set, facts)
    modalities = {
        "supported": result["supported"],
        "conditional": result["conditional"],
        "not_applicable": result["not_applicable"],
        "blocked": result["blocked"],
        "not_offered": result["not_offered"],
        "facts": facts,
        "audit": result["audit"],
    }
    direction = result["direction"]
    offered = result["supported"] + [c["id"] for c in result["conditional"]]

    # 7. panels and negative evidence
    panels = {
        **context,
        "tractability": tractability_panel(result["supported"] + [c["id"] for c in result["conditional"]] + result["not_applicable"], ot),
        "safety": safety_flags(direction, ot, tol),
    }
    if ot is not None and ot.status == "ok" and ot.expression_breadth_tissues is not None:
        panels["expression_breadth"] = {"tissues": ot.expression_breadth_tissues, "source": "Open Targets baselineExpression"}
    neg, panel = evaluate_claims(ot=ot, upstream=upstream, tissues=tissues, considered=considered, as_of=as_of, share_alike_panel=params.share_alike_panel)

    # 8. decision (SB9 flags never change it, I5)
    decision = result["decision"]
    if decision == "proceed" and (panels["safety"] or has_flag(neg)):
        decision = "proceed_with_flags"
    out = {
        "notice": NOTICE,
        "case_id": case_id,
        "target": {"gene": _gene_block(target), "disease": {"id": target.disease.id}},
        "decision": decision,
        "direction": direction,
        "mechanism": res.block(),
        "modalities": modalities,
        "panels": panels,
        "negative_evidence": neg,
        "abstentions": [],
        "resources": _resources(ot, sub, run_utc, "9d" in enabled, "9b" in enabled),
        "risk_ledger": _ledger(res, ot),
        "handoff": _handoff(direction, result["blocked"], False),
    }
    if panel is not None:
        out["share_alike_panel"] = panel
    events: list[dict[str, str]] = []
    hi_state = sens(hi_score, sub.s4c is not None, dosage_date, dosage_pin)["state"]
    if "9a" in enabled:
        out["mechanism_map"] = build_mechanism_map(
            s4c=sub.s4c,
            gene_ids=gene_ids,
            constraint=constraint,
            tolerance=tol,
            mech_set=res.mech_set,
            offered=offered,
            evidence=res.evidence,
            mave=(sub.mave_registry or {}).get(target.gene.ensembl) if sub.mave_registry is not None else None,
        )
    if "9b" in enabled:
        out["reach_map"] = build_reach_map(
            considered=considered, tissues=tissues, table=reach_table, cds=target.cds_length_nt, cap=params.vector_capacity_nt, expression=expression
        )
    if "9c" in enabled:
        if sub.criteria_table is None:
            notes.append("9c: no criteria table was supplied, so the block is omitted")
        else:
            table = CriteriaTable.model_validate(sub.criteria_table)
            block, events = build_oligo_criteria(
                table=table,
                variants=variants,
                mech_set=res.mech_set,
                hi_state=hi_state,
                as_of=as_of,
                requested_mode=params.oligo_mode,
                newer_known=sub.criteria_newer_version_known,
                run_ref=sub.run_ref,
                run_utc=run_utc,
            )
            if block is None:
                notes.append("9c: the as-of date is before the criteria existed, so the block is refused and omitted")
            else:
                out["oligo_criteria"] = apply_assessor_record(block, sub.assessor_record, table) if sub.assessor_record else block
    if gate_block is not None:
        out["validity_gate"] = gate_block
    contract.assert_valid(out)
    return TargetAssessment(out, events, res.notes + notes)


def assess_case(
    case: S09Input,
    *,
    run_utc: str,
    open_targets: Mapping[str, OpenTargetsSlice] | None = None,
    tier3: Mapping[str, Tier3Input] | None = None,
    sub: SubstepInputs | None = None,
) -> list[TargetAssessment]:
    """Assess every target of an input. `open_targets` and `tier3` are keyed by the Ensembl id; the as-of date defaults to the date of `run_utc`."""
    as_of = case.as_of or run_utc[:10]
    return [
        assess_target(
            t,
            case_id=case.case_id,
            alpha=case.alpha,
            params=case.params,
            as_of=as_of,
            run_utc=run_utc,
            ot=(open_targets or {}).get(t.gene.ensembl),
            tier3=(tier3 or {}).get(t.gene.ensembl),
            sub=sub,
        )
        for t in case.targets
    ]


def assess_bundle(bundle: CaseBundle) -> list[TargetAssessment]:
    """Run a worked-example bundle (the `examples/` input) end to end."""
    return assess_case(bundle.input, run_utc=bundle.run_utc, open_targets=bundle.open_targets, tier3=bundle.tier3, sub=bundle.substeps)
