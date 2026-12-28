"""SF6 4.4 plan-preview ranges, run ceiling, cap checks and kill switch (task F6-07; OWNER "cap defaults" built under its default, label DEFAULT_ASSUMED).

Unit costs are A10 section 5.2's, as `budget_arithmetic.py` quotes them in the SF6 examples: one credit per variant for the variant stages, two per gene for
the gene
stages, one per protein for `structure_resolve`, three per gene for `repurposing_hypotheses`, `structure_predict` 0 to 240 (likely 90) and `pocket_and_ligand`
0 to 120
(a 40-minute Job at CPU-seconds over 20). Wall-clock figures are placeholders, not measurements. Tier monthly credits (Free 300, Researcher 4,000, Lab 20,000)
are A10's
as quoted there. At R1 credits are quota units, not payments (D-SF6-2 a). The hard ceiling is the sum of the stage maxima; dispatch refuses any stage whose
hold would
push the run past it (denial code `insufficient_credits`, as `genoarch_dag` uses) or past a member cap (`member_cap_reached`, this package's word: SL06's
reason names
were not read, UNVERIFIED). The kill switch is in-platform: engaging it denies every dispatch in its scope (`kill_switch_engaged`, UNVERIFIED word).

This module estimates; IMP33's `genoarch_replay.plan_preview` previews cohort and lab usage by label, which is a different object.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from typing import Any, Optional, Sequence

from .decisions import Settings

TIER_MONTHLY_CREDITS = {"Free": 300, "Researcher": 4000, "Lab": 20000}
GPU_OR_BATCH_TIERS = ("t2_gpu", "t3_batch")
INSUFFICIENT_CREDITS = "insufficient_credits"
MEMBER_CAP_REACHED = "member_cap_reached"
KILL_SWITCH_ENGAGED = "kill_switch_engaged"


@dataclass(frozen=True)
class StageEstimate:
    """One stage's credit range and its placeholder wall-clock range in seconds."""

    stage: str
    tier: str
    credits_min: int
    credits_likely: int
    credits_max: int
    wall_clock_s: tuple[int, int, int]
    note: str = ""
    status_if_run_now: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "stage": self.stage,
            "tier": self.tier,
            "credits": {"min": self.credits_min, "likely": self.credits_likely, "max": self.credits_max},
            "wall_clock_s": list(self.wall_clock_s),
            "note": self.note,
        }
        if self.status_if_run_now is not None:
            out["status_if_run_now"] = self.status_if_run_now
        return out


def estimate_case(n_variants: int, n_genes: int, n_proteins: int) -> list[StageEstimate]:
    """Stage estimates for a case with these counts (A10 unit costs)."""
    out: list[StageEstimate] = []
    for name in ("variant_consequence", "variant_frequency", "clinical_assertion"):
        out.append(StageEstimate(name, "t1_cpu", n_variants, n_variants, n_variants, (5, 20, 60)))
    for name in ("expression_evidence", "mechanism_context", "target_assessment"):
        out.append(StageEstimate(name, "t1_cpu", 2 * n_genes, 2 * n_genes, 2 * n_genes, (5, 30, 90)))
    out.append(StageEstimate("structure_resolve", "t1_cpu", n_proteins, n_proteins, n_proteins, (5, 15, 45)))
    out.append(StageEstimate("repurposing_hypotheses", "t1_cpu", 3 * n_genes, 3 * n_genes, 3 * n_genes, (5, 30, 90)))
    out.append(StageEstimate("structure_predict", "t2_gpu", 0, 90, 240, (0, 60, 240), "runs only if structure_resolve abstains; ceiling 240 (A10)"))
    out.append(StageEstimate("pocket_and_ligand", "t3_batch", 0, 120, 120, (0, 2400, 2400), "40-minute Job at CPU-s / 20 = 120 credits (A10)"))
    return out


@dataclass(frozen=True)
class PlanPreview:
    """The range the user sees before confirming, and the ceiling dispatch enforces."""

    tier: str
    stages: tuple[StageEstimate, ...]
    totals: dict[str, int]
    wall_clock_totals_s: dict[str, int]
    hard_ceiling_credits: int
    monthly_credits: int
    share_of_monthly_at_ceiling: float
    denied_if_run_now: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "tier": self.tier,
            "monthly_credits": self.monthly_credits,
            "stages": [s.to_dict() for s in self.stages],
            "totals_credits": dict(self.totals),
            "totals_wall_clock_s": dict(self.wall_clock_totals_s),
            "hard_ceiling_credits": self.hard_ceiling_credits,
            "share_of_monthly_allowance_at_ceiling": self.share_of_monthly_at_ceiling,
            "denied_if_run_now": list(self.denied_if_run_now),
            "ceiling_rule": "dispatch refuses any stage whose reserve would push the run above hard_ceiling_credits; the user sees the range before confirming",
        }


def preview(estimates: Sequence[StageEstimate], tier: str) -> PlanPreview:
    """Totals and the ceiling for a tier. On the Free tier the GPU and batch stages are denied if run now and count 0 (A10; the SF6 example shows 59 credits
    and two denied)."""
    if tier not in TIER_MONTHLY_CREDITS:
        raise ValueError(f"unknown tier {tier!r}")
    denied = tuple(e.stage for e in estimates if tier == "Free" and e.tier in GPU_OR_BATCH_TIERS)
    kept = [e for e in estimates if e.stage not in denied]
    totals = {"min": sum(e.credits_min for e in kept), "likely": sum(e.credits_likely for e in kept), "max": sum(e.credits_max for e in kept)}
    wall = {"min": sum(e.wall_clock_s[0] for e in kept), "likely": sum(e.wall_clock_s[1] for e in kept), "max": sum(e.wall_clock_s[2] for e in kept)}
    monthly = TIER_MONTHLY_CREDITS[tier]
    shown = tuple(
        dataclasses.replace(e, credits_min=0, credits_likely=0, credits_max=0, status_if_run_now="DENIED (insufficient_credits)") if e.stage in denied else e
        for e in estimates
    )
    return PlanPreview(tier, shown, totals, wall, totals["max"], monthly, round(totals["max"] / monthly, 4), denied)


@dataclass(frozen=True)
class DispatchDecision:
    """Dispatch refusal or go-ahead for one stage hold. A refusal sends nothing and charges nothing."""

    allowed: bool
    code: Optional[str]
    reason: Optional[str]


@dataclass
class KillSwitch:
    """In-platform kill switch by scope: `*` for everything, or a stage or resource name. Engaged scopes deny dispatch."""

    engaged: dict[str, str] = field(default_factory=dict)

    def engage(self, scope: str, reason: str) -> None:
        self.engaged[scope] = reason

    def release(self, scope: str) -> None:
        self.engaged.pop(scope, None)

    def blocks(self, stage: str, resource: Optional[str] = None) -> Optional[str]:
        for scope in ("*", stage, resource or ""):
            if scope and scope in self.engaged:
                return self.engaged[scope]
        return None


def dispatch_check(
    stage: str,
    hold: int,
    *,
    ceiling: int,
    reserved_so_far: int,
    member_used: int = 0,
    settings: Settings = Settings(),
    kill: Optional[KillSwitch] = None,
    resource: Optional[str] = None,
) -> DispatchDecision:
    """Refuse at dispatch when the kill switch is engaged, the hold would pass the run ceiling, or the member cap (when one is set) would be passed."""
    if kill is not None:
        why = kill.blocks(stage, resource)
        if why is not None:
            return DispatchDecision(False, KILL_SWITCH_ENGAGED, why)
    if hold < 0:
        raise ValueError("a hold is a non-negative integer")
    if reserved_so_far + hold > ceiling:
        return DispatchDecision(False, INSUFFICIENT_CREDITS, "run_ceiling")
    if settings.member_cap_credits is not None and member_used + reserved_so_far + hold > settings.member_cap_credits:
        return DispatchDecision(False, MEMBER_CAP_REACHED, "member_cap")
    return DispatchDecision(True, None, None)
