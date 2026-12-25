"""S08 task 10: alert policy glue (S08 section 4.6 and 5 (iii); SB7 section 4 8h for the weekly digest). Built under DEFAULT_ASSUMED (email provider
and DPA: OWNER).

`genoarch_routing.alert_decision` and `LookBudget` already decide whether an alert fires at the per-look level `alpha_case / horizon_looks`; this module adds
what the backlog row lists around them: the look state across several looks, the notices (alerts, downgrades, refutations, "watch paused"), the weekly digest
and the rule that notices go to the account holder only. Downgrades and refutations get the same prominence as answers (S08 section 4.6).

A notice names no gene, no variant and no phenotype: the email draft carries a link placeholder (S08 section 4.6). Nothing is sent: delivery needs an email
provider and a data processing agreement that the owner has not chosen (A9), so the email form is a draft text and `sent` is always false. No clock is read.
"""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional, Sequence

from genoarch_routing.common import RoutingError, make_abstention
from genoarch_routing.triggers import weekly_digest
from genoarch_routing.watch import LookBudget, alert_decision, transition_of

from .common_ext import ext_abstention, ext_output, opaque_id
from .settings import DEFAULT_ALERTS, AlertPolicy

EVENT_KINDS = ("abstain_to_answer", "answer_changed", "downgrade", "refuted")  # S08 section 4.6
LINK_PLACEHOLDER = "[link to the case page]"
AUTOMATED_LABEL = "Automated notice. Research use only."
ADDRESS_PLACEHOLDER = "ACCOUNT_HOLDER_ADDRESS_PLACEHOLDER"  # a person's own account supplies the real one; this file holds none
_BASE = "A resource release changed the evidence for one of your cases"
TEXTS = {
    "abstain_to_answer": _BASE + ": the case moved from no answer to an answer. Open the case page to review what changed.",
    "answer_changed": _BASE + ": the answer changed. Open the case page to review what changed.",
    "downgrade": _BASE + ": an earlier answer was withdrawn. Open the case page to review what changed.",
    "refuted": _BASE + ": an earlier answer was refuted. Open the case page to review what changed.",
    "watch_paused": "Watch paused for one of your cases: no alert was raised on this look. Open the case page to see why.",
}
PAUSE_REASONS = {
    "integrity_mismatch": "the replay of the earlier run did not reproduce its output hash",
    "undatable_resource": "a resource in the dependency closure cannot be dated",
    "look_budget_spent": "the look budget for this case is spent",
}
_PAUSE_TEMPLATE = {"integrity_mismatch": "integrity_mismatch", "undatable_resource": "undatable_resource"}  # reasons that `genoarch_routing` already words


def make_notice(case_ref: str, kind: str, *, policy: AlertPolicy = DEFAULT_ALERTS, reason: Optional[str] = None) -> Dict[str, Any]:
    """One notice for the account holder. `case_ref` is an opaque reference the application resolves locally; the text names nothing about the case."""
    if kind not in TEXTS:
        raise RoutingError("notice kind is not one of the alert events or watch_paused")
    if kind == "watch_paused" and reason not in PAUSE_REASONS:
        raise RoutingError("a watch_paused notice needs one of the three withheld reasons")
    text = TEXTS[kind] + (" Reason: " + PAUSE_REASONS[reason] + "." if kind == "watch_paused" else "")
    body = {"case_ref": case_ref, "kind": kind, "reason": reason if kind == "watch_paused" else None}
    notice: Dict[str, Any] = {
        "notice_id": opaque_id("nt_", body, 12),
        "case_ref": case_ref,
        "kind": kind,
        "recipient": "account_holder",
        "automated": True,
        "label": AUTOMATED_LABEL,
        "prominence": "high",
        "text": text,
        "link": LINK_PLACEHOLDER,
        "channel": policy.channel,
        "sent": False,
    }
    if policy.channel == "email":
        notice["email_draft"] = {
            "to": ADDRESS_PLACEHOLDER,
            "subject": "Automated notice about a case",
            "body": text + " " + LINK_PLACEHOLDER + " " + AUTOMATED_LABEL,
            "provider": None,
        }
    return notice


def run_look(
    budget: LookBudget,
    *,
    case_ref: str,
    prev: Mapping[str, Any],
    new: Mapping[str, Any],
    rule_passed: bool,
    integrity: str = "reproduced",
    undatable: Sequence[str] = (),
    refuted: bool = False,
    policy: AlertPolicy = DEFAULT_ALERTS,
) -> Dict[str, Any]:
    """One look of one watch: decide, spend one look of the budget, write the notice. `prev` and `new` hold `status` and `answer` (the answer label or None).

    Returns a sealed output. `ANSWERED` when the look ran (an alert may or may not fire); `ABSTAINED` when the alert was withheld (integrity
    mismatch, an undatable
    resource, a spent budget), with a `watch_paused` notice, never silence. The budget in the output is the budget after the look.
    """
    transition = transition_of(prev["status"], prev.get("answer"), new["status"], new.get("answer"), refuted=refuted)
    decision = alert_decision(transition, rule_passed=rule_passed, integrity=integrity, budget=budget, undatable=undatable)
    after = budget if decision["withheld_reason"] == "look_budget_spent" else budget.spend()
    budget_view = {
        "alpha_case": after.alpha_case,
        "horizon_looks": after.horizon_looks,
        "used": after.used,
        "remaining": after.remaining,
        "per_look_alpha": after.level,
    }
    notes = [policy.note()]
    reason = decision["withheld_reason"]
    if reason is not None:
        abstention = (
            make_abstention(_PAUSE_TEMPLATE[reason], {"per_look_alpha": decision["per_look_alpha"]})
            if reason in _PAUSE_TEMPLATE
            else ext_abstention(
                "look_budget_spent",
                "Watch paused: the look budget for this case is spent, so no alert was raised.",
                "A person must review the case and decide whether to renew the watch.",
                "renew_watch",
                {"per_look_alpha": decision["per_look_alpha"]},
            )
        )
        return ext_output(
            "ABSTAINED",
            notes,
            cascade_status="ABSTAINED",
            abstention=abstention,
            alert=decision,
            budget=budget_view,
            notices=[make_notice(case_ref, "watch_paused", policy=policy, reason=reason)],
        )
    notices = [make_notice(case_ref, decision["event"], policy=policy)] if decision["fire"] else []
    return ext_output("ANSWERED", notes, alert=decision, budget=budget_view, notices=notices)


def digest_notices(events: Sequence[Mapping[str, Any]], *, case_refs: Mapping[str, str], policy: AlertPolicy = DEFAULT_ALERTS) -> List[Dict[str, Any]]:
    """The weekly digest of logged (not alert) events: one notice per case and ISO week, listing counts per event kind and nothing else (SB7 section 4 8h).

    `events` are `genoarch_routing` trigger events (they carry the case id); `case_refs` maps each case id to the opaque reference shown to the account holder.
    """
    out: List[Dict[str, Any]] = []
    for case_id, weeks in weekly_digest(events).items():
        for entry in weeks:
            counts: Dict[str, int] = {}
            for kind in entry["event_kinds"]:
                counts[kind] = counts.get(kind, 0) + 1
            body = {"case_ref": case_refs[case_id], "iso_week": entry["iso_week"], "counts": counts}
            out.append(
                {
                    "notice_id": opaque_id("nt_", body, 12),
                    **body,
                    "kind": "weekly_digest",
                    "recipient": "account_holder",
                    "automated": True,
                    "label": AUTOMATED_LABEL,
                    "channel": policy.channel,
                    "link": LINK_PLACEHOLDER,
                    "sent": False,
                }
            )
    return out
