"""SF6 section 6 replay executor and coverage report on F5 pins (task F6-11; OWNER D-SF6-6 under its default (b), label DEFAULT_ASSUMED).

Replay re-runs a past run on its own pins; as-of picks a past date (SF6 section 6: "A10 blurs the two"). This module is the F5-pin side of replay:

1. `replay_policy`: under D-SF6-6 (b) the Free tier replays its own runs within the 30-day retention and as-of date selection stays paid. Option (a), no
  replay on Free,
   is one setting away (`Settings.free_replay_own_runs`).
2. Pin readiness (`pins.replay_readiness`): a run whose pinned bytes are gone or fail their digest ends `replay_impossible` with the F5 text, and the stored
  result is untouched.
3. Only then is the injected `replay_fn` called; the intended one wraps `genoarch_dag.replay`. A different as-of date is a new run, not a replay.
4. A coverage report: the as-of replay matrix classes of the run's pins.

Quotas, case-derived refusals, sealed records and diffs belong to `genoarch_replay` (IMP33, F6c) and are not repeated here.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Mapping, Optional, Sequence

from .decisions import Settings
from .models import Pin, Registry
from .pins import Holdings, ReplayReadiness, coverage_classes, replay_readiness

PAID_TIERS = ("Researcher", "Lab")
CODE_NOT_ON_FREE = "REPLAY_NOT_ON_FREE"
CODE_NOT_OWN_RUN = "REPLAY_NOT_OWN_RUN"
CODE_RETENTION = "REPLAY_RETENTION_EXPIRED"
CODE_ASOF_PAID = "ASOF_SELECTION_PAID"  # the code words on this line are this package's (UNVERIFIED): SF6 names the rule, not the codes


@dataclass(frozen=True)
class PolicyDecision:
    allowed: bool
    action: str  # replay, new_run, denied
    code: Optional[str]
    reason: Optional[str]


def replay_policy(
    tier: str, *, own_run: bool, run_age_days: int, requested_asof: Optional[str], record_asof: Optional[str], settings: Settings = Settings()
) -> PolicyDecision:
    """Decide replay, new run or denial for a tier. A date other than the record's is a new run on paid tiers and a denial on Free."""
    different_date = requested_asof is not None and requested_asof != record_asof
    if tier == "Free":
        if not settings.free_replay_own_runs:
            return PolicyDecision(False, "denied", CODE_NOT_ON_FREE, "the Free tier does not replay (D-SF6-6 option a)")
        if not own_run:
            return PolicyDecision(False, "denied", CODE_NOT_OWN_RUN, "the Free tier replays its own runs only")
        if run_age_days > settings.free_retention_days:
            return PolicyDecision(False, "denied", CODE_RETENTION, f"the run is older than the {settings.free_retention_days}-day retention")
        if different_date:
            return PolicyDecision(False, "denied", CODE_ASOF_PAID, "choosing another as-of date is a paid feature")
        return PolicyDecision(True, "replay", None, None)
    if tier in PAID_TIERS:
        return PolicyDecision(True, "new_run" if different_date else "replay", None, None)
    return PolicyDecision(False, "denied", "TIER_UNKNOWN", "an unknown tier is refused")


@dataclass(frozen=True)
class ReplayOutcome:
    status: str  # replayed, denied, replay_impossible, new_run
    code: Optional[str]
    readiness: Optional[ReplayReadiness]
    coverage: dict[str, Any]
    report: Optional[dict[str, Any]]
    notices: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "code": self.code,
            "readiness": self.readiness.to_dict() if self.readiness else None,
            "coverage": self.coverage,
            "report": self.report,
            "notices": list(self.notices),
        }


def execute_replay(
    *,
    pins: Sequence[Pin],
    registry: Registry,
    holdings: Holdings,
    tier: str,
    own_run: bool,
    run_age_days: int,
    record_asof: Optional[str],
    requested_asof: Optional[str],
    replay_fn: Callable[[], Any],
    settings: Settings = Settings(),
) -> ReplayOutcome:
    """Policy, then pin readiness, then the injected replay. `replay_fn` is not called unless every step before it allows."""
    coverage = coverage_classes(pins, registry, holdings)
    decision = replay_policy(tier, own_run=own_run, run_age_days=run_age_days, requested_asof=requested_asof, record_asof=record_asof, settings=settings)
    if not decision.allowed:
        return ReplayOutcome("denied", decision.code, None, coverage, None, (decision.reason or "",))
    if decision.action == "new_run":
        return ReplayOutcome("new_run", None, None, coverage, None, ("another as-of date is a new run, not a replay",))
    readiness = replay_readiness(pins, registry, holdings)
    if readiness.replay == "replay_impossible":
        return ReplayOutcome("replay_impossible", "REPLAY_IMPOSSIBLE", readiness, coverage, None, tuple(p.message for p in readiness.pins if p.message))
    report = replay_fn()
    as_dict: Optional[Mapping[str, Any]] = report.to_dict() if hasattr(report, "to_dict") else report
    return ReplayOutcome("replayed", None, readiness, coverage, dict(as_dict) if as_dict is not None else None)
