"""Approval of a golden-value change under D-SL10-3 (SL10 sections 4.1, 5 and 10): DEFAULT_ASSUMED, two distinct approvers and never in the commit under
test.

`genoarch_qa.apply_update` and `update_refusals` already refuse an update with too few approvers, no reason, no change or the code commit; but their
`min_approvers` defaults to 1, while the spec's recommended default for D-SL10-3 is the owner plus a second reviewer. This module supplies that
default through `GateSettings` and turns a refusal into the coded outcome of SL10 section 5 (SNAPSHOT_UNAPPROVED, "a second approver").
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Optional

from genoarch_qa import GoldenCase, apply_update, rules
from genoarch_qa.golden import update_refusals
from genoarch_qa.models import FieldRule

from .constants import DEFAULT_ASSUMED, DEFAULT_SETTINGS, GateSettings

DECISION_ID = "D-SL10-3"


@dataclass(frozen=True)
class ApprovalOutcome:
    """The result of asking to change a golden value: APPROVED, SNAPSHOT_UNAPPROVED (too few approvers) or REFUSED (any other refusal)."""

    status: str
    problems: tuple[str, ...]
    approvers: tuple[str, ...]
    message: Optional[str]
    resolved_by: Optional[str]
    label: str = DEFAULT_ASSUMED
    decision_id: str = DECISION_ID


def _bare(hash_ref: str) -> str:
    return hash_ref[7:] if hash_ref.startswith("sha256:") else hash_ref


def distinct_approvers(names: Sequence[str]) -> tuple[str, ...]:
    """The named approvers with blanks and repeats (after trimming, ignoring case) removed, sorted so the order of the request never matters."""
    seen: dict[str, str] = {}
    for name in names:
        trimmed = name.strip() if isinstance(name, str) else ""
        if trimmed:
            seen.setdefault(trimmed.lower(), trimmed)
    return tuple(sorted(seen.values()))


def judge_update(
    old_hash: str,
    new_hash: str,
    approvers: Sequence[str],
    reason: str,
    update_commit: str,
    code_commit: str,
    settings: GateSettings = DEFAULT_SETTINGS,
    unchanged: Optional[bool] = None,
) -> ApprovalOutcome:
    """Decide whether a change of an expected value may be recorded. Too few distinct approvers is SNAPSHOT_UNAPPROVED, the row's own reason code.
    `unchanged` overrides the comparison of the two hashes (true when only field rules change and nothing differs)."""
    named = distinct_approvers(approvers)
    problems = tuple(update_refusals(old_hash, new_hash, list(named), reason, update_commit, code_commit, settings.min_approvers, unchanged))
    if len(named) < settings.min_approvers:
        message = rules.abstention_message("SL10-GOLDEN", "SNAPSHOT_UNAPPROVED")
        return ApprovalOutcome("SNAPSHOT_UNAPPROVED", problems, named, message, rules.resolved_by("SL10-GOLDEN", "SNAPSHOT_UNAPPROVED"))
    if problems:
        return ApprovalOutcome("REFUSED", problems, named, None, None)
    return ApprovalOutcome("APPROVED", (), named, None, None)


def approve_update(
    case: GoldenCase,
    new_hash: Optional[str],
    new_fields: Optional[Sequence[FieldRule]],
    approvers: Sequence[str],
    reason: str,
    approved_on: str,
    update_commit: str,
    code_commit: str,
    settings: GateSettings = DEFAULT_SETTINGS,
) -> tuple[Optional[GoldenCase], ApprovalOutcome]:
    """A copy of `case` with new expected values and the outcome, or (None, outcome) when the update is not allowed. The old case is never changed."""
    named = distinct_approvers(approvers)
    old_hash = case.expected.output_hash or ""
    hash_same = new_hash is None or _bare(new_hash) == _bare(old_hash)
    fields_same = new_fields is None or list(new_fields) == list(case.expected.fields)
    outcome = judge_update(old_hash, new_hash or old_hash, named, reason, update_commit, code_commit, settings, unchanged=hash_same and fields_same)
    if outcome.status != "APPROVED":
        return None, outcome
    try:
        updated = apply_update(case, new_hash, new_fields, list(named), reason, approved_on, update_commit, code_commit, min_approvers=settings.min_approvers)
    except ValueError as exc:  # a refusal that update_refusals could not see (nothing to update, or a hash form the case does not accept)
        return None, ApprovalOutcome("REFUSED", (str(exc),), named, None, None)
    return updated, outcome


def changes_approved(outcomes: Sequence[ApprovalOutcome]) -> bool:
    """True when every change was approved. The `changes_approved` argument of `genoarch_qa.golden_measurement`; an empty list is not an approval."""
    return bool(outcomes) and all(o.status == "APPROVED" for o in outcomes)
