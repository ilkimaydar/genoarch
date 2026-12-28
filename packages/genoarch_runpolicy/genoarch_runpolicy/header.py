"""F6a, the run header block, the settings counter and the fields a run request and a run record gain (SX1 section 4, task SX1-15).

The header (every output of a run prints it): the error budget, the as-of date, the exclusions, carry-forward, the first 12 characters of the policy hash,
the number of settings tried on this case version, the budget note ("not an error rate for this person"), and one line per stage that says its budget
or "budget not applicable". The text goes through the shared output guard before it is released, because a policy name is user text.

The counter is the number of distinct `policy` values on `run.start` audit rows for a case (and, given a spec hash, for one case version). The row carries
the full 64-character policy hash, so two policies never collide, and a renamed policy adds none because the name is not hashed. It reads audit rows only,
so deleting run records cannot lower it (SX1-D6 option a). One `run.start` row is written per run; a retry writes none (SX2 conflicts table).

A run request gains `profile_hash` and `knowledge_asof` (both already fields of `genoarch_schema.RunRequest`, so `stamp_request` builds that model). A run
record gains `policy` and `settings_tried{version, case}`: `genoarch_schema.RunRecord` is a closed model with no such fields, so `record_addendum` returns
them as a separate block, and the proposed change to the model is in docs/impl/IMP32/PATCH_NOTES.md. Stamp the count when the run completes, not when it is
read (SX2 conflicts table: a seal could otherwise drift).
"""
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from genoarch_schema import RunRequest

from .audit import AuditLog, rows_of
from .budget import Binding
from .policy import STAGE_DEFAULT, RunPolicy
from .refusal import guarded_release
from .texts import render


def exclusion_text(policy: RunPolicy) -> str:
    """`RES_X, class C` style text from the sorted, de-duplicated exclusions; `none` when there are none."""
    body = policy.normalised()["exclude"]
    parts = list(body["resource_ids"]) + ["class " + letter for letter in body["licence_classes"]]
    return ", ".join(parts) or "none"


def budget_lines(policy: RunPolicy, stages: Sequence[str], bindings: Mapping[str, Binding]) -> Dict[str, str]:
    """One text per stage: its error budget, `stage default`, or `budget not applicable` when no calibrated gate binds."""
    lines: Dict[str, str] = {}
    for stage in stages:
        binding = bindings.get(stage)
        if binding is None or binding.kind == "none":
            lines[stage] = render("BUDGET_NA")
        elif policy.alpha == STAGE_DEFAULT:
            lines[stage] = "stage default error budget"
        else:
            lines[stage] = f"error budget {policy.alpha}"
    return lines


def header_lines(policy: RunPolicy, tried: int, budgets: Mapping[str, str]) -> List[str]:
    """The policy block printed in every output header: the summary line, the counter, the budget note, then one line per stage in stage-id order.

    This is the raw builder: it prints the policy name as given, and the name is user text. Anything that leaves the process goes through `release_header`,
    which runs the shared guard first (VER15-25)."""
    body = policy.normalised()
    alpha_text = "stage defaults" if policy.alpha == STAGE_DEFAULT else policy.alpha
    summary = render(
        "HEADER",
        name=policy.policy_name or "unnamed",
        alpha_text=alpha_text,
        asof_text=policy.knowledge_asof or "latest held",
        excl_text=exclusion_text(policy),
        cf_text="on" if body["carry_forward"] else "off",
        hash12=policy.policy_hash[:12],
    )
    counter = render("TRIED_ONE" if tried == 1 else "TRIED_MANY", n=tried)
    lines = [summary, counter, render("BUDGET_NOTE")]
    lines.extend(f"{stage}: {text}" for stage, text in sorted(budgets.items()))
    return lines


def release_header(log: AuditLog, policy: RunPolicy, tried: int, budgets: Mapping[str, str], at: str) -> Tuple[bool, Any]:
    """The header lines through the shared guard. A pass returns `(True, lines)`; a hit (a policy name that reads as a directive, say) writes one refusal
    event and returns `(False, refusal)` with the fixed text and no part of the name."""
    return guarded_release(log, stage="F6a", target="run_header", output=header_lines(policy, tried, budgets), at=at)


def run_start_detail(policy: RunPolicy, tier: str, spec: str) -> Dict[str, str]:
    """The detail of a `run.start` audit row: `tier`, the full policy hash and the case-version hash (`spec`), all short tokens."""
    return {"tier": tier, "policy": policy.policy_hash, "spec": spec}


def settings_tried(audit_rows: Any, case_id: str, spec: Optional[str] = None) -> int:
    """Distinct `policy` values on `run.start` rows for `case_id` (and for one case version when `spec` is given). Reads audit rows only."""
    seen = {
        row["detail"]["policy"]
        for row in rows_of(audit_rows)
        if row["action"] == "run.start" and row["case_id"] == case_id and "policy" in row["detail"] and (spec is None or row["detail"].get("spec") == spec)
    }
    return len(seen)


def stamp_request(policy: RunPolicy, *, governance_id: str, stages: Sequence[str], ceiling_credits: Any) -> RunRequest:
    """A `genoarch_schema.RunRequest` that carries the policy: `profile_hash` is the policy hash and `knowledge_asof` is the policy's own date."""
    return RunRequest(
        governance_id=governance_id,
        profile_hash=policy.policy_hash,
        stages=list(stages),
        knowledge_asof=policy.knowledge_asof,
        ceiling_credits=ceiling_credits,
    )


def record_addendum(policy: RunPolicy, *, tried_version: int, tried_case: int) -> Dict[str, Any]:
    """The fields a run record gains (SX1 section 2): the policy as hashed, its hash, and `settings_tried{version, case}`. Call it when the run completes."""
    return {
        "policy": policy.normalised(),
        "policy_hash": policy.policy_hash,
        "settings_tried": {"version": tried_version, "case": tried_case},
    }
