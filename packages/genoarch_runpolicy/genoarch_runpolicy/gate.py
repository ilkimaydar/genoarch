"""The run policy as a `genoarch_dag` governance gate (composition by import; SF6 section 2 gate contract).

The stage runner asks a gate before every stage (`GateRequest`: stage, the resources it uses, the request's as-of date). `policy_gate` returns such a gate
for one `RunPolicy`: it denies a stage whose request carries another as-of date than the policy's (POLICY_ASOF_MISMATCH), when a required resource has no
held release the as-of rule accepts (ASOF_NO_SNAPSHOT, nothing substituted), or when the stage cannot take the policy's error budget (POLICY_ALPHA_*).
It never denies for an exclusion: a stage that loses an excluded resource still runs and the run header names it (SX1 check F6A-4.04).

The dag requires a denial code of the form `GOV_*`. The code here is `GOV_` plus the refusal code of this package (for example `GOV_ASOF_NO_SNAPSHOT`);
those names are this package's pick (UNVERIFIED: F1 owns the `GOV_` namespace and has not listed them). `detail` carries the fixed refusal text, which
holds no input. `dispatch` is the whole-run check made once before any stage starts; this gate is the same rules applied one stage at a time, for a runner
that asks per stage.
"""
from genoarch_dag import GateDecision, GateRequest, GovernanceGate

from .budget import check_alpha
from .dispatch import DispatchContext, Refusal, check_request, resolve_asof
from .policy import RunPolicy

GATE_PREFIX = "GOV_"


def policy_gate(policy: RunPolicy, context: DispatchContext) -> GovernanceGate:
    """A gate (a plain callable `GateRequest -> GateDecision`) that applies `policy` to each stage the runner is about to dispatch."""

    def gate(request: GateRequest) -> GateDecision:
        refusal = check_request(policy, {"knowledge_asof": request.knowledge_asof}) or resolve_asof(policy, context.holdings)
        if refusal is None:
            result = check_alpha(policy, request.stage, context.bindings, context.calibration_sets, context.strata.get(request.stage), context.free_alpha)
            if not result.ok:
                refusal = Refusal(result.code or "POLICY_ALPHA_UNAVAILABLE", result.text or "", result.resolves_with, request.stage)
        if refusal is None:
            return GateDecision.allow()
        return GateDecision.deny(GATE_PREFIX + refusal.code, ",".join(refusal.resolves_with), refusal.text)

    return gate
