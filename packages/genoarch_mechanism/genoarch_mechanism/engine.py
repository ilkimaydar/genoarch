"""The S06 engine: affected set, module runs, one vote per family, the verdict rules of section 4.6, abstention, ledger and output (backlog tasks 10 and 11).

Order of decisions for one gene (section 4.6 and 5): fewer than `min_families` families with an LLR is FAMILY_COVERAGE_LOW; otherwise the family LLRs are
summed (each already a mean over its modules, so correlated modules of one family cast one vote) and an 80 percent interval is drawn; plausible needs an
interval above 0, a likelihood ratio of at least `lr_plausible` and a family other than network; implausible needs an LLR below the stratum's conformal
threshold, a coverage weight of at least 0.8 and a stratum with 100 calibration cases; a low LLR in a smaller stratum is IMPLAUSIBLE_WITHHELD; everything else
is INCONCLUSIVE. Unassessable is the default. The prior (S01 posterior) is carried in the input and never multiplied in. Nothing here is a clinical result.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date
from typing import Optional

from genoarch_connectors.results import format_timestamp
from genoarch_schema import canonical_json, sha256_hex

from . import abstain
from .affected import AffectedSet, map_affected
from .calibration import combine_interval, conformal_threshold
from .constants import (
    FAMILIES,
    IMPLAUSIBLE_MIN_COVERAGE,
    MIN_STRATUM_N,
    NONCODING_CONSEQUENCES,
    PROVENANCE_ACTIVITY,
    RUO_NOTICE,
    STAGE_NAME,
)
from .models import (
    Candidate,
    Evidence,
    FamilyOut,
    GraphEdge,
    ModuleBlock,
    ResourceStamp,
    RiskLedger,
    RunFlags,
    S06Input,
    S06Output,
    VerdictOut,
    to_jsonable,
)
from .modules import (
    ModuleResult,
    Recorder,
    RunContext,
    eligible_for_variant_effect,
    run_alliance,
    run_conservation,
    run_gtex,
    run_hpa,
    run_string,
)
from .registry import GATED_ONLY, MODULES, RUNNABLE, SPLICE_MODULES, PinChoice, gate, resolve_pin


class CalibrationNotAdmissible(ValueError):
    """The residual correlation between family LLRs is above the section 4.6 limit, so a plain sum is not admissible and the stack is not built."""


def r2(value: float) -> float:
    """Round to two decimals and turn -0.0 into 0.0, so outputs are byte-stable."""
    return round(value, 2) + 0.0


@dataclass
class FamilyBuild:
    """One family of one gene before it becomes a `FamilyOut`."""

    name: str
    llr: Optional[float]
    ci: Optional[tuple[float, float]]
    n_cal: Optional[int]
    bin_id: Optional[str]
    evidence: list[Evidence]
    reason: Optional[str]
    modules: list[ModuleResult]

    def to_model(self) -> FamilyOut:
        """The output form; numbers are rounded to two decimals here and nowhere else."""
        if self.llr is None:
            return FamilyOut(name=self.name, evidence=tuple(self.evidence), reason=self.reason or "no module produced an LLR")  # type: ignore[arg-type]
        assert self.ci is not None
        return FamilyOut(
            name=self.name,
            llr=r2(self.llr),
            ci80=(r2(self.ci[0]), r2(self.ci[1])),
            n_cal=self.n_cal,
            bin=self.bin_id,  # type: ignore[arg-type]
            evidence=tuple(self.evidence),
        )


def build_family(name: str, results: list[ModuleResult], seed: str, ctx: RunContext) -> FamilyBuild:
    """One vote per family: the mean of the module LLRs that exist (section 4.6). The interval is the module's own for one module, Monte Carlo for more."""
    counted = [r for r in results if r.llr is not None and r.ci80 is not None]
    evidence = [e for r in results for e in r.evidence]
    if not counted:
        reasons = sorted({r.reason for r in results if r.reason})
        return FamilyBuild(name, None, None, None, None, evidence, "; ".join(reasons) if reasons else "no module ran for this family", results)
    llr = sum(r.llr for r in counted if r.llr is not None) / len(counted)
    pairs = [(r.llr, r.ci80) for r in counted if r.llr is not None and r.ci80 is not None]
    ci = pairs[0][1] if len(pairs) == 1 else combine_interval([pairs], seed, ctx.mc_draws)  # type: ignore[arg-type]
    bins = "+".join(sorted({r.bin_id for r in counted if r.bin_id}))
    return FamilyBuild(name, llr, ci, min(r.n_cal for r in counted if r.n_cal is not None), bins or None, evidence, None, results)


def variant_effect_family(
    cand: Candidate,
    pins: dict[str, PinChoice],
    blocked: dict[str, ModuleBlock],
    licence_blocked: set[str],
    inp: S06Input,
    ctx: RunContext,
    rec: Recorder,
    seed: str,
) -> tuple[Optional[FamilyBuild], list[str], list[ModuleResult]]:
    """Section 4.5 for one gene: eligible variants, permitted splice modules, stored predictions recomputed against MANE Select, best variant minus ln(k).

    Returns the family (None when the gene has no variant), the blocked modules that applied, and the module results (for stamps).
    """
    if not cand.variants:
        return None, [], []
    eligible = []
    why: list[str] = []
    for variant in cand.variants:
        ok, reason = eligible_for_variant_effect(variant.id, variant.consequence, variant.splice_dist, NONCODING_CONSEQUENCES)
        (eligible if ok else why).append(variant if ok else reason)
    if not eligible:
        return FamilyBuild("variant_effect", None, None, None, None, [], why[0], []), [], []
    applied_blocks = sorted(m for m in (*SPLICE_MODULES, *GATED_ONLY) if m in licence_blocked)
    evidence: list[Evidence] = []
    per_variant: list[tuple[float, tuple[float, float], str, int]] = []
    results: list[ModuleResult] = []
    for variant in eligible:
        mods: list[ModuleResult] = []
        for name in SPLICE_MODULES:
            if name in blocked or name not in pins:
                continue
            row = ctx.bundle.splice.get(name, {}).get(variant.id)
            result = ModuleResult(name, "variant_effect")
            if row is None:
                continue
            if not row.mane_select_recomputed:
                result.reason = "precomputed score not recomputed against MANE Select (section 4.5): shown, not counted"
                evidence.append(
                    Evidence(
                        source=MODULES[name].resource,
                        version=pins[name].version,
                        key="max_delta",
                        value=round(row.max_delta, 2),
                        note="not recomputed against MANE Select: not counted",
                    )
                )
                mods.append(result)
                continue
            table = ctx.tables.modules.get(name)
            evidence.append(
                Evidence(
                    source=MODULES[name].resource,
                    version=pins[name].version,
                    key="max_delta",
                    value=round(row.max_delta, 2),
                    note="stored prediction recomputed against MANE Select",
                )
            )
            if table is None:
                result.reason = "splice score has no calibration table: shown, not counted"
                mods.append(result)
                continue
            chosen = table.lookup(row.max_delta)
            result.llr, result.ci80, result.bin_id, result.n_cal = chosen.llr, chosen.ci80, chosen.id, table.n_cal
            mods.append(result)
        results.extend(mods)
        counted = [m for m in mods if m.llr is not None and m.ci80 is not None]
        if counted:
            pairs = [(m.llr, m.ci80) for m in counted]
            mean = sum(p[0] for p in pairs) / len(pairs)
            ci = pairs[0][1] if len(pairs) == 1 else combine_interval([pairs], f"{seed}:{variant.id}", ctx.mc_draws)  # type: ignore[arg-type]
            per_variant.append((mean, ci, "+".join(sorted({m.bin_id for m in counted if m.bin_id})), min(m.n_cal for m in counted if m.n_cal is not None)))
        if "ucsc" in pins and "ucsc" not in blocked:
            evidence.extend(run_conservation(variant.id, pins["ucsc"], ctx, rec))
    if not per_variant:
        if applied_blocks and not any(m not in blocked for m in SPLICE_MODULES if m in pins):
            reason = f"no permitted splice predictor under operator_profile={inp.operator_profile}"
        else:
            reason = "regulatory and conservation modules are uncalibrated in v0: shown, not counted (section 4.5)"
        return FamilyBuild("variant_effect", None, None, None, None, evidence, reason, results), applied_blocks, results
    k = len(per_variant)
    best = max(per_variant, key=lambda row: row[0])
    shift = math.log(k)
    llr, ci = best[0] - shift, (best[1][0] - shift, best[1][1] - shift)
    return FamilyBuild("variant_effect", llr, ci, best[3], best[2] or None, evidence, None, results), applied_blocks, results


def _coverage_of(expression: FamilyBuild) -> float:
    """The largest coverage weight among the expression modules that counted (my reading of 'coverage weight' in section 4.6, UNVERIFIED)."""
    return max((m.coverage or 0.0 for m in expression.modules if m.llr is not None), default=0.0)


def decide(
    gene: str,
    builds: dict[str, FamilyBuild],
    aff: AffectedSet,
    inp: S06Input,
    ctx: RunContext,
    missing_kinds: dict[str, Optional[str]],
    gate_modules: list[str],
) -> VerdictOut:
    """The verdict of one gene (section 4.6 with the section 5 abstentions)."""
    params = inp.params
    families = tuple(builds[name].to_model() for name in FAMILIES if name in builds)
    gates = tuple(abstain.licence_gate(m) for m in sorted(gate_modules))
    counted = [builds[name] for name in FAMILIES if name in builds and builds[name].llr is not None]
    if len(counted) < params.min_families:
        absent = {name: missing_kinds.get(name) for name in FAMILIES if name not in {c.name for c in counted}}
        primary = abstain.family_coverage_low(gene, [c.name for c in counted], absent, params.min_families)
        return VerdictOut(gene=gene, verdict="unassessable", families=families, abstentions=(primary, *gates))
    llr = r2(sum(r2(c.llr) for c in counted if c.llr is not None))
    lo, hi = combine_family_sums(counted, f"{ctx.mc_seed}:{gene}", ctx)
    ci = (r2(lo), r2(hi))
    plausible = ci[0] > 0 and llr >= math.log(params.lr_plausible) and any(c.name != "network" for c in counted)
    if plausible:
        return VerdictOut(gene=gene, verdict="plausible", llr=llr, llr_ci80=ci, families=families, abstentions=gates)
    stratum = aff.stratum
    table = ctx.tables.strata.get(stratum) if stratum else None
    n_cal = table.n_cal if table else 0
    threshold = conformal_threshold(table.causal_llrs, params.alpha6) if table else None
    low = threshold is not None and llr < min(threshold, 0.0)
    expression = builds.get("expression")
    if low and stratum and table:
        if n_cal < MIN_STRATUM_N:
            return VerdictOut(
                gene=gene,
                verdict="unassessable",
                llr=llr,
                llr_ci80=ci,
                families=families,
                abstentions=(abstain.implausible_withheld(gene, llr, n_cal, stratum), *gates),
            )
        if expression is not None and _coverage_of(expression) >= IMPLAUSIBLE_MIN_COVERAGE:
            return VerdictOut(gene=gene, verdict="implausible", llr=llr, llr_ci80=ci, families=families, abstentions=gates)
    missing = [name for name in FAMILIES if name not in {c.name for c in counted}]
    return VerdictOut(
        gene=gene, verdict="unassessable", llr=llr, llr_ci80=ci, families=families, abstentions=(abstain.inconclusive(gene, ci[0], ci[1], missing), *gates)
    )


def combine_family_sums(counted: list[FamilyBuild], seed: str, ctx: RunContext) -> tuple[float, float]:
    """The 80 percent interval of the sum over families, by Monte Carlo over each family's modules (section 4.6). Variant-effect modules are treated as one."""
    groups: list[list[tuple[float, tuple[float, float]]]] = []
    for family in counted:
        pairs = [(m.llr, m.ci80) for m in family.modules if m.llr is not None and m.ci80 is not None]
        if family.name == "variant_effect" or not pairs:
            assert family.llr is not None and family.ci is not None
            pairs = [(family.llr, family.ci)]
        groups.append(pairs)  # type: ignore[arg-type]
    return combine_interval(groups, seed, ctx.mc_draws)


def run_s06(inp: S06Input, ctx: RunContext) -> S06Output:
    """Run Step 6 on one case. Deterministic for a given input, fixtures, tables, clock and seed; nothing leaves the process except through `ctx.transport`."""
    if ctx.tables.needs_stack():
        raise CalibrationNotAdmissible("the residual correlation between family LLRs is above 0.3: a logistic stack is needed and is not built (section 4.6)")
    as_of = date.fromisoformat(inp.as_of) if inp.as_of else None
    moment_day = ctx.clock().date().isoformat()
    rec = Recorder(ctx)
    if ctx.prov is not None:
        ctx.prov.append("stage_started", run_id=ctx.run_id, at=_stamp_time(ctx), stage=STAGE_NAME, activity=PROVENANCE_ACTIVITY)
    aff = map_affected(inp.phenotype, inp.tissue_override, ctx.bundle)

    blocked: dict[str, ModuleBlock] = {}
    pins: dict[str, PinChoice] = {}
    pin_table = {module: [row.model_dump() for row in rows] for module, rows in ctx.bundle.pins.items()}
    licence_blocked: set[str] = set()
    for name in RUNNABLE:
        profile_block = gate(name, inp.operator_profile)
        if profile_block is not None:
            blocked[name] = profile_block
            licence_blocked.add(name)
            continue
        if name == "ucsc" and inp.build != "GRCh38":
            blocked[name] = ModuleBlock(module=name, reason="track names are verified for hg38 only (section 3)")
            continue
        pin, block = resolve_pin(name, as_of, pin_table)
        if block is not None:
            blocked[name] = block
        elif pin is not None:
            pins[name] = pin

    verdicts: list[VerdictOut] = []
    stamps: dict[str, ResourceStamp] = {}
    edges: set[tuple[str, str, str]] = set()
    used_blocks: dict[str, ModuleBlock] = {}
    hpa_used = False
    for cand in inp.candidates:
        symbol = cand.gene.symbol
        if not aff.covered:
            verdicts.append(
                VerdictOut(gene=symbol, verdict="unassessable", abstentions=(abstain.tissue_not_covered(symbol, aff.tissues, aff.cell_types, aff.stage),))
            )
            continue
        seed = f"{ctx.mc_seed}:{symbol}"
        builds: dict[str, FamilyBuild] = {}
        expression_results: list[ModuleResult] = []
        if "gtex" in pins:
            expression_results.append(run_gtex(cand, aff, pins["gtex"], ctx, rec))
        elif "gtex" in blocked:
            used_blocks["gtex"] = blocked["gtex"]
        if "hpa" in pins:
            expression_results.append(run_hpa(cand, aff, pins["hpa"], ctx, rec))
        elif "hpa" in blocked:
            used_blocks["hpa"] = blocked["hpa"]
        builds["expression"] = build_family("expression", expression_results, seed, ctx)
        network_results = [run_string(cand, inp.phenotype, pins["string"], ctx, rec)] if "string" in pins else []
        if "string" in blocked:
            used_blocks["string"] = blocked["string"]
        builds["network"] = build_family("network", network_results, seed, ctx)
        organism_results = [run_alliance(cand, inp.phenotype, pins["alliance"], ctx, rec)] if "alliance" in pins else []
        if "alliance" in blocked:
            used_blocks["alliance"] = blocked["alliance"]
        builds["organism"] = build_family("organism", organism_results, seed, ctx)
        variant_family, gate_modules, variant_results = variant_effect_family(cand, pins, blocked, licence_blocked, inp, ctx, rec, seed)
        if variant_family is not None:
            builds["variant_effect"] = variant_family
        for name in gate_modules:
            used_blocks[name] = blocked[name]
        if "ucsc" in blocked and any(eligible_for_variant_effect(v.id, v.consequence, v.splice_dist, NONCODING_CONSEQUENCES)[0] for v in cand.variants):
            used_blocks["ucsc"] = blocked["ucsc"]
        splice_blocked = [m for m in gate_modules if m in SPLICE_MODULES]
        missing_kinds = {"variant_effect": MODULES[(splice_blocked or gate_modules)[0]].kind if gate_modules else None}
        for family in builds.values():
            for module in family.modules:
                if module.stamp is not None and (module.evidence or module.llr is not None):
                    stamps.setdefault(module.stamp.name, module.stamp)
                    hpa_used = hpa_used or (module.module == "hpa" and bool(module.evidence))
                for edge in module.edges:
                    edges.add(edge)
        for module in variant_results:
            if module.llr is not None or module.reason:
                stamps.setdefault(
                    MODULES[module.module].resource,
                    ResourceStamp(
                        name=MODULES[module.module].resource,
                        version=pins[module.module].version,
                        licence_class=MODULES[module.module].licence_class,
                        attribution_req=ctx.bundle.attribution.get(MODULES[module.module].resource),
                        release_date=pins[module.module].release_date,
                        pin_kind=pins[module.module].pin_kind,
                    ),
                )
        if any(e.source == "UCSC" for e in builds.get("variant_effect", FamilyBuild("", None, None, None, None, [], None, [])).evidence) and "ucsc" in pins:
            ucsc = pins["ucsc"]
            stamps.setdefault(
                "UCSC",
                ResourceStamp(
                    name="UCSC",
                    version=ucsc.version,
                    licence_class="B",
                    attribution_req=ctx.bundle.attribution.get("UCSC"),
                    release_date=ucsc.release_date,
                    pin_kind=ucsc.pin_kind,
                ),
            )
        verdicts.append(decide(symbol, builds, aff, inp, ctx, missing_kinds, gate_modules))

    n_cal = ctx.tables.strata[aff.stratum].n_cal if aff.stratum in ctx.tables.strata else None
    guaranteed = (
        aff.stratum is not None
        and n_cal is not None
        and n_cal >= MIN_STRATUM_N
        and conformal_threshold(ctx.tables.strata[aff.stratum].causal_llrs, inp.params.alpha6) is not None
    )
    ledger = RiskLedger(guarantee="stratum" if guaranteed else "none", alpha_spent=inp.params.alpha6 if guaranteed else None, stratum=aff.stratum, n_cal=n_cal)
    graph_edges = tuple(
        GraphEdge(**{"from": gene, "to": term, "type": "ortholog_model_phenotype_concordant", "source": "Alliance", "date": inp.as_of or moment_day})
        for gene, term, _ in sorted(edges)
    )
    output = S06Output(
        notice=RUO_NOTICE,
        affected=aff.to_model(),
        verdicts=tuple(verdicts),
        resources=tuple(stamps[name] for name in sorted(stamps)),
        run_flags=RunFlags(
            licence_taint="CC-BY-SA-3.0" if hpa_used else None, modules_blocked=tuple(used_blocks[m] for m in sorted(used_blocks)), stale_evidence=False
        ),
        risk_ledger=ledger,
        graph_edges=graph_edges,
    )
    if ctx.prov is not None:
        ctx.prov.append(
            "stage_succeeded",
            run_id=ctx.run_id,
            at=_stamp_time(ctx),
            stage=STAGE_NAME,
            activity=PROVENANCE_ACTIVITY,
            output_hash=output_digest(output),
            detail={"verdicts": len(output.verdicts), "unassessable": sum(1 for v in output.verdicts if v.verdict == "unassessable")},
        )
    return output


def _stamp_time(ctx: RunContext) -> str:
    return format_timestamp(ctx.clock())


def output_digest(output: S06Output) -> str:
    """SHA-256 of the canonical JSON of the output (the `output_digest` that provenance and golden files carry)."""
    return sha256_hex(canonical_json(to_jsonable(output)))
