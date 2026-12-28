"""SB5-08: the 5b ordering under decision SB5-D4 and the hand-off to S08.

Ledger dedup and the cost classes C0 to C4 are built in `genoarch_reconcile.rank_candidates` (IMP27). What this module adds:

* `rank_with_defaults`: the ordering of D4 (cost class, then gain, no weights) taken from the settings; the other value, `gain_per_cost`, needs the
owner's weights and
  raises without them (IMP27 falls back to the default order silently, which would hide the missing weights).
* `route_to_s08`: the route a 5b abstention (`resolves_with` `reanalysis_later`, SB5 section 5) or a withheld S05 gate leads to in `genoarch_routing`:
the cascade status, the
  re-analysis watch route R04 with the look budget fed by this package's looks ledger (SB5-D7), and nothing else. S08 decides the other routes; a
  person starts any of them.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Literal, Optional

from genoarch_reconcile import S05Result, rank_candidates
from genoarch_reconcile.models_sb5 import S5bInput, S5bOutput
from genoarch_routing.routing import RoutingState, route_case

from ._base import Short, Strict, digest
from .defaults import DEFAULT_SETTINGS, ExtSettings, assumed_all
from .looks import LooksLedger


class Ranked5b(Strict):
    output: S5bOutput
    default_assumed: list[dict[str, Any]]


def rank_with_defaults(inp: S5bInput, settings: ExtSettings = DEFAULT_SETTINGS) -> Ranked5b:
    """5b under D4. The input's own `ordering` is replaced by the settings' value; `gain_per_cost` without `cost_weights` is refused."""
    if settings.ordering == "gain_per_cost" and not inp.cost_weights:
        raise ValueError("gain_per_cost ordering needs cost weights, which are the owner's to set (SB5-D4); none were given")
    use = inp.model_copy(update={"ordering": settings.ordering})
    return Ranked5b(output=rank_candidates(use), default_assumed=assumed_all(("SB5-D4",), settings))


class S08Handoff(Strict):
    """What S08 gets from the reconcile family. `routes_r04` is the sealed routing rule R04 for this state; `plan_digest` hashes the whole plan S08 returned."""

    cascade_status: Literal["ABSTAINED", "ANSWERED"]
    reanalysis_requested: bool
    looks_used: int
    r04: dict[str, Any]
    n_routes: int
    plan_digest: str
    note: Short = "Routes are proposals for a person; nothing here submits, sends or schedules anything."
    default_assumed: list[dict[str, Any]]


def route_to_s08(
    s05: S05Result,
    out_5b: Optional[S5bOutput] = None,
    looks: Optional[LooksLedger] = None,
    settings: ExtSettings = DEFAULT_SETTINGS,
    state_fields: Optional[Mapping[str, Any]] = None,
) -> S08Handoff:
    """Build S08's routing state from the S05 gate and the 5b result and ask S08 for its plan. A re-analysis watch is requested when 5b abstained with
    `reanalysis_later` or
    the S05 gate withheld its answer; the watch starts `local` (a hosted watch is S08's own owner decision). `state_fields` adds or overrides any
    `RoutingState` field (S19 and S08
    facts this package does not hold, such as the count of present HPO terms); it cannot override the cascade status."""
    status: Literal["ABSTAINED", "ANSWERED"] = "ANSWERED" if s05.output.gate.answered else "ABSTAINED"
    reanalysis = (
        bool(out_5b is not None and out_5b.abstained and any(r.get("action") == "reanalysis_later" for r in out_5b.resolves_with)) or status == "ABSTAINED"
    )
    used = 0 if looks is None or looks.policy == "off" else looks.n_looks
    fields = {**(state_fields or {}), "cascade_status": status, "watch_mode": "local" if reanalysis else "off", "looks_used": used}
    plan = route_case(RoutingState(**fields))
    r04 = next(r for r in plan["routes"] if r["rule"] == "R04")
    return S08Handoff(
        cascade_status=status,
        reanalysis_requested=reanalysis,
        looks_used=used,
        r04=r04,
        n_routes=len(plan["routes"]),
        plan_digest=digest(plan),
        default_assumed=assumed_all(("SB5-D7", "SB5-D4"), settings),
    )


__all__ = ["Ranked5b", "S08Handoff", "rank_with_defaults", "route_to_s08"]
