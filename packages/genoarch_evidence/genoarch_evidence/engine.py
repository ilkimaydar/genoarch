"""The rule engine: evidence items in, a research triage tier or an abstention with a reason out (S04 sections 2, 4.5 and 5).

`assess` is a pure function of its input and an optional calibration table: no clock, no network, no randomness. For each variant it
  1. runs the automated criteria for the route of its consequence (module `criteria`) and screens the person-entered items (module `entered`);
  2. caps PP3 jointly with PM1 where both exist, sums the points, and reads the tier from the published bands;
  3. withholds the tier, with a coded reason, when no criterion could be evaluated, when strong evidence points both ways, or when a firm tier has no
     validated threshold for its class; a VUS needs no gate (S04 section 5);
  4. adds the model probability under the prior and odds, five sensitivity settings, the points to the neighbouring tiers, and the deterministic list
     of what a person could still enter.
A tier is a label for a range of points. The output carries the research-use-only notice at the top and a short notice in every variant message.
"""

from __future__ import annotations

from typing import Any, Optional, Union

from . import licences
from .calibration import RULES, CalibrationTable, mondrian_class
from .codes import ENTERED_BY_CODE, WITHHELD_BY_DESIGN
from .combiners import pp3_pm1_cap, route_consequence
from .criteria import Outcome, evaluate_variant
from .entered import ScreenResult, screen_user_evidence
from .models import Direction, EvidenceItem, GeneContext, S03Variant, S04Input, strength_for_points
from .points import posterior, prior_sensitivity, round_p, tier_from_points
from .tables import select_table
from .vus import resolution
from .wording import (
    ABSTENTION_RESOLVES,
    BANNER_PP3_PM1_CAP,
    BANNER_SPEC_ID,
    MOVE_NONE,
    MOVE_OPTIONS_NONE,
    MOVE_VUS,
    NEEDS,
    RUO_NOTICE,
    TIER_MESSAGE,
    TIER_RANGE,
    WITHHELD_MESSAGE,
    abstention_message,
    render,
)

STAGE = "S04"
RULESETS = {"tavtigian2020_points": 1}
RESERVED_RULESETS = ("acmg2015_combining", "svc_v4")  # named by S04 4.1; not built (the combining table and the v4 rules are not in the specification files)
DEFAULT_SPEC = "clingen-svi-general"  # the example output's value; UNVERIFIED as a name
PARTIAL_CODES = frozenset(
    {"NO_PREDICTOR_IN_DOMAIN", "PREDICTOR_DISCORDANT", "LICENCE_DENIED", "ASOF_BEFORE_TABLE", "ASOF_NO_VERSION", "PREDICTOR_NOT_SUPPLIED"}
)
LOEUF_CUTOFFS = {"gnomad_v2.1.1": 0.35, "gnomad_v4.1.1": 0.45}  # S04 sections 4.3 and 6: 0.35 (v2) and 0.45 (v4.1.1); other releases: no cutoff stated
CONFLICT_POINTS = 4  # opposed evidence of Strong (4 points) or more on both sides (S04 section 5; the reference's value)


class InputRefused(ValueError):
    """The input cannot be assessed at all (not a per-item matter). `code` is `RULESET_NOT_AVAILABLE` or `RULESET_UNKNOWN`; the message holds no input."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def parse_ruleset(text: str) -> tuple[str, int]:
    """`id@version` (version defaults to 1). Reserved rulesets and unknown ones are refused."""
    name, _, version = text.partition("@")
    if name in RESERVED_RULESETS:
        raise InputRefused("RULESET_NOT_AVAILABLE")
    if name not in RULESETS or (version and version != str(RULESETS[name])):
        raise InputRefused("RULESET_UNKNOWN")
    return name, RULESETS[name]


def _abstention(code: str, values: dict[str, Any], variant: Optional[str]) -> dict[str, Any]:
    return {
        "code": code,
        "message": abstention_message(code, **values),
        "resolves_with": [{"action": action} for action in ABSTENTION_RESOLVES[code]],
        "variant": variant,
    }


def _apply_joint_cap(items: list[EvidenceItem], banners: list[str], route: str) -> list[EvidenceItem]:
    """PP3 plus PM1 may not pass Strong (S04 4.2), missense only. PP3 gives way."""
    if route != "missense":
        return items
    pm1 = next((i for i in items if i.code == "PM1"), None)
    pp3 = next((i for i in items if i.code == "PP3" and i.automation == "auto"), None)
    if pm1 is None or pp3 is None:
        return items
    capped = pp3_pm1_cap(pp3.points, pm1.points)
    if capped == pp3.points:
        return items
    banners.append(BANNER_PP3_PM1_CAP)
    kept = [i for i in items if i is not pp3]
    if capped > 0:
        detail = dict(pp3.detail or {})
        detail["cap"] = "pp3_pm1"
        kept.insert(0, pp3.model_copy(update={"points": capped, "strength": strength_for_points(capped), "detail": detail}))
    return kept


def _profile(items: list[EvidenceItem]) -> str:
    names: list[str] = []
    for item in items:
        if item.code in ("PP3", "BP4") and item.detail:
            for key in ("primary", "concordance"):
                if key in item.detail:
                    names.append(item.detail[key]["predictor"])
    return "+".join(sorted(set(names))) or "none"


def _constraint(context: Optional[GeneContext]) -> Optional[dict[str, Any]]:
    if context is None or context.loeuf is None:
        return None
    release = context.constraint_release
    return {"loeuf": context.loeuf, "release": release, "cutoff": LOEUF_CUTOFFS.get(release or ""), "context_only": True}


def _message(tier: Optional[str], total: int, status: str, resolution_block: dict[str, Any]) -> str:
    if status != "issued" or tier is None:
        return WITHHELD_MESSAGE
    if tier != "VUS":
        return render(TIER_MESSAGE, tier=tier, total=total, range=TIER_RANGE[tier], move=MOVE_NONE)
    options = [o["evidence_code"] for o in resolution_block["vus_resolution"] if o["reaches"] == "LP"][:4]
    move = render(
        MOVE_VUS,
        lp_floor=6,
        gap_lp=resolution_block["points_to"]["LP"],
        lb_ceiling=-1,
        gap_lb=abs(resolution_block["points_to"]["LB"]),
        options=" or ".join(options) if options else MOVE_OPTIONS_NONE,
    )
    return render(TIER_MESSAGE, tier=tier, total=total, range=TIER_RANGE[tier], move=move)


def _assess_variant(
    variant: S03Variant,
    inp: S04Input,
    user: ScreenResult,
    calibration: Optional[CalibrationTable],
) -> tuple[dict[str, Any], Outcome, list[dict[str, Any]], list[EvidenceItem]]:
    """One variant: its record, the evaluator outcome, its abstentions and its accepted person-entered items."""
    context = inp.gene_context.get(variant.vep.gene)
    outcome: Outcome = evaluate_variant(variant, context, inp.params, inp.as_of)
    banners = list(outcome.banners)
    mine = [a.item for a in user.accepted if a.variant == variant.id]
    route, _term = route_consequence(variant.vep.consequence)
    items = _apply_joint_cap(outcome.items + mine, banners, route)
    pathogenic = sum(i.points for i in items if i.points > 0)
    benign = sum(i.points for i in items if i.points < 0)
    total = pathogenic + benign
    klass = mondrian_class(route, context.mechanism if context else "unknown", _profile(items))
    evaluated = list(dict.fromkeys(outcome.evaluated + [i.code for i in mine]))
    abstentions = [_abstention(code, values, variant.id) for code, values in outcome.abstentions]

    points_tier: Optional[str] = None
    tier: Optional[str] = None
    status = "withheld"
    if not evaluated:
        abstentions.append(_abstention("NO_EVIDENCE", {}, variant.id))
    elif pathogenic >= CONFLICT_POINTS and -benign >= CONFLICT_POINTS:
        points_tier = tier_from_points(total)
        codes = ", ".join(i.code for i in items if abs(i.points) >= 1)
        abstentions.append(_abstention("CRITERIA_CONFLICT", {"codes": codes}, variant.id))
    else:
        points_tier = tier_from_points(total)
        if points_tier == "VUS":
            tier, status = "VUS", "issued"
        else:
            lb, target, n, issued = "not available", _target(points_tier), 0, False
            if calibration is not None:
                gate = calibration.gate(klass, points_tier, total)
                lb, target, n, issued = ("not available" if gate.lb is None else f"{gate.lb:.2f}"), f"{gate.target:.2f}", gate.n, gate.issued
            if issued:
                tier, status = points_tier, "issued"
            else:
                abstentions.append(
                    _abstention("CALIBRATION_GATE", {"points_tier": points_tier, "points": total, "lb": lb, "target": target, "n": n}, variant.id)
                )

    scored = points_tier is not None
    insilico = sum(i.points for i in items if i.code in ("PP3", "BP4"))
    calibrated = calibration.probability(klass, total) if (calibration is not None and scored) else None
    probability: dict[str, Any] = {
        "p_bayes": round_p(posterior(total, inp.params.prior, inp.params.c)) if scored else None,
        "prior": inp.params.prior,
        "c": inp.params.c,
        "p_insilico_only": round_p(posterior(insilico, inp.params.prior, inp.params.c)) if (scored and insilico != 0) else None,
        "p_calibrated": calibrated,
        "calibration_status": "map_not_fitted" if calibration is None else ("fitted" if calibrated else "outside_reference_range_or_class_unknown"),
        "prior_sensitivity": prior_sensitivity(total) if scored else [],
    }
    used_groups = {ENTERED_BY_CODE[i.code].group for i in mine}
    block = resolution(total, used_groups) if scored else {"points_to": None, "vus_resolution": []}
    not_evaluated = list(outcome.not_evaluated)
    for group in ("PS2/PM6", "PM3", "PP1/BS4", "PS3/BS3", "PS4", "BS2"):
        if group not in used_groups:
            not_evaluated.append({"code": group, "needs": NEEDS[group]})
    record: dict[str, Any] = {
        "id": variant.id,
        "gene": variant.vep.gene,
        "hgvs": {k: v for k, v in (("transcript", variant.vep.mane_select), ("c", variant.vep.hgvsc), ("p", variant.vep.hgvsp)) if v},
        "route": route,
        "evidence": [i.model_dump(mode="json", exclude_none=True) for i in items],
        "criteria_evaluated": evaluated,
        "not_evaluated": not_evaluated,
        "withheld_by_design": list(WITHHELD_BY_DESIGN),
        "points": {"pathogenic": pathogenic, "benign": benign, "total": total},
        "call": {"points_tier": points_tier, "tier": tier, "status": status},
        "probability": probability,
        "points_to": block["points_to"],
        "vus_resolution": block["vus_resolution"],
        "mondrian_class": klass,
        "abstention_codes": [a["code"] for a in abstentions],
        "banners": banners,
        "user_message": _message(tier, total, status, block),
    }
    constraint = _constraint(context)
    if constraint is not None:
        record["constraint"] = constraint
    return record, outcome, abstentions, mine


def _target(points_tier: str) -> str:
    rule = {"P": "P", "LP": "LP_or_P", "LB": "LB_or_B", "B": "B"}[points_tier]
    return f"{RULES[rule]['target']:.2f}"


def assess(data: Union[S04Input, dict[str, Any]], *, calibration: Optional[CalibrationTable] = None) -> dict[str, Any]:
    """Assess every variant of an S04 input. Returns a plain, JSON-able dictionary (the S04 output of section 2 with this package's additions).

    Raises `InputRefused` for a ruleset that is reserved or unknown and `pydantic.ValidationError` for an input that does not fit the contract. A
    per-item problem (a person-entered item that is refused, a predictor that is not allowed in this mode) never raises: it is listed.
    """
    inp = data if isinstance(data, S04Input) else S04Input.model_validate(data)
    ruleset_id, ruleset_version = parse_ruleset(inp.params.ruleset)
    user = screen_user_evidence(list(inp.user_evidence), variant_ids={v.id for v in inp.variants}, run_as_of=inp.as_of)
    parts = [_assess_variant(v, inp, user, calibration) for v in inp.variants]
    records = [p[0] for p in parts]
    outcomes = [p[1] for p in parts]
    abstentions = [a for p in parts for a in p[2]]

    used = sorted({name for o in outcomes for name in o.used})
    denied = sorted({(d["id"], d["reason"]) for o in outcomes for d in o.denied})
    banners = list(dict.fromkeys(b for r in records for b in r["banners"]))
    if inp.params.spec_id:
        banners.append(BANNER_SPEC_ID)
    if not any(r["call"]["status"] == "issued" for r in records):
        verdict = "abstained"
    elif any(r["call"]["status"] != "issued" for r in records) or any(a["code"] in PARTIAL_CODES for a in abstentions) or user.refused:
        verdict = "partial"
    else:
        verdict = "complete"
    resources: list[dict[str, Any]] = []
    for name in used:
        decision = licences.gate(name, inp.params.licence_mode, inp.as_of)
        resources.append({"name": name, "version": decision.version, "licence": decision.licence, "class": decision.licence_class})
    table = select_table(inp.as_of)
    if table is not None and any("PP3/BP4" in r["criteria_evaluated"] for r in records):
        resources.append({"name": "pp3_bp4_calibration", "version": f"doi:{table.doi} Table 1", "published": table.published})
    resources.append({"name": "gnomad", "version": "as stated by the frequency step (S03); not re-read here", "class": "C_pending_owner_decision"})
    ledger: dict[str, Any] = {
        "stage": STAGE,
        "guarantee": "none",
        "stratum": None,
        "n_cal": None,
        "alpha_spent": None,
        "calibration_asof": None,
        "reason": "calibration map not fitted",
    }
    if calibration is not None:
        ledger.update(
            {
                "guarantee": "gate",
                "n_cal": sum(c["n"] for c in calibration.classes.values()),
                "calibration_asof": calibration.asof,
                "reason": "fixed-sequence validated thresholds on the supplied reference cases",
            }
        )
    return {
        "stage": STAGE,
        "case_id": inp.case_id,
        "notice": RUO_NOTICE,
        "verdict": verdict,
        "ruleset": {"id": ruleset_id, "version": ruleset_version, "spec": inp.params.spec_id or DEFAULT_SPEC, "prior": inp.params.prior, "c": inp.params.c},
        "as_of": inp.as_of,
        "abstentions": abstentions,
        "refused_evidence": [r.to_dict() for r in user.refused],
        "banners": banners,
        "licence": {"mode": inp.params.licence_mode, "used": used, "denied": [{"id": i, "reason": reason} for i, reason in denied]},
        "resources": resources,
        "variants": records,
        "risk_ledger": ledger,
        "graph_edges": _graph_edges(outcomes, user),
    }


def _graph_edges(outcomes: list[Outcome], user: ScreenResult) -> list[dict[str, str]]:
    edges: list[dict[str, str]] = []
    for outcome in outcomes:
        edges.extend(outcome.edges)
    for accepted in user.accepted:
        item = accepted.item
        edges.append(
            {
                "from": item.source,
                "to": f"{item.code}:{accepted.variant}",
                "type": "supports" if item.direction is Direction.PATHOGENIC else "opposes",
                "source": item.source,
                "stage": STAGE,
            }
        )
    return edges
