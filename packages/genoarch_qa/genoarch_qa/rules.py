"""The SL10 verdict rules as plain functions of (class, status, reason code), with no model imports so the models can use them.

SL10 section 2 states the rules (read 2026-12-23):

* HOLD: a blocker FAIL or an unattributed golden change. It wins over the next.
* ABSTAINED_NO_DECISION: a blocker NOT_RUN, an unallowed BLOCKED, or a measurement on other pins (PIN_DRIFT).
* RELEASE otherwise.

Where the text is silent this module chooses the safer reading and says so here (the README repeats the list for the owner):

1. A FAIL on a `fail_closed` or `blocked_allowed` row also gives HOLD (a failing criterion never releases). SL10 names only the blocker.
2. A NOT_RUN on a `fail_closed` or `blocked_allowed` row gives ABSTAINED_NO_DECISION. SL10's clause names a blocker, but the example file's
   RELEASE rule reads "no NOT_RUN or unallowed BLOCKED row", and ENG01 says fail_closed criteria block. Without this a status order in which
   NOT_RUN is worse than an unallowed BLOCKED would not be monotone.
3. A `report_only` row never changes the verdict, except that a stale measurement (PIN_DRIFT) abstains, as the clause has no class qualifier.
4. BLOCKED is allowed only on a `blocked_allowed` row; on any other class it is the "unallowed BLOCKED" of the text.
"""
from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Optional

from .constants import VERDICTS

GATING_CLASSES = frozenset({"blocker", "fail_closed", "blocked_allowed"})

# Which statuses a row of each class may carry. SL10 does not tabulate this; the pairs below are the ones its examples and rows imply.
LEGAL_STATUSES: dict[str, frozenset[str]] = {
    "blocker": frozenset({"PASS", "FAIL", "NOT_RUN", "BLOCKED"}),
    "fail_closed": frozenset({"PASS", "FALLBACK", "FAIL", "NOT_RUN", "BLOCKED"}),
    "blocked_allowed": frozenset({"PASS", "FAIL", "BLOCKED", "NOT_RUN"}),
    "report_only": frozenset({"REPORTED", "NOT_RUN"}),
}

LEVEL_NONE, LEVEL_ABSTAIN, LEVEL_HOLD = 0, 1, 2
_LEVEL_TO_VERDICT = {LEVEL_NONE: "RELEASE", LEVEL_ABSTAIN: "ABSTAINED_NO_DECISION", LEVEL_HOLD: "HOLD"}

ABSTAIN_MESSAGE = (
    "Release not decided: criterion {criterion_id} has no valid measurement on this candidate ({reason_code}). "
    "No release was declared and the previous release stays current. This is not a test failure."
)
# SL10 section 5, "Resolved by". The wording is ours; the pairing of reason code and action is the spec's.
RESOLVED_BY: dict[str, str] = {
    "NOT_RUN": "run the test for {criterion_id}",
    "PIN_DRIFT": "re-measure {criterion_id} on the candidate pins",
    "LABELS_UNOBTAINABLE": "obtain the labels for {criterion_id}",
    "OWNER_INPUT_MISSING": "the owner supplies the missing input for {criterion_id}",
    "LEAKAGE_UNSTRATIFIED": "declare the items in section 8.2 (1) to (4) and add the overlap and no-overlap strata",
    "SNAPSHOT_UNAPPROVED": "a second approver signs off the changed snapshot for {criterion_id}",
}


def row_level(row_class: str, status: str, reason_code: Optional[str]) -> int:
    """How strongly one row stops a release: 0 none, 1 abstain, 2 hold."""
    if row_class == "report_only":
        return LEVEL_ABSTAIN if reason_code == "PIN_DRIFT" else LEVEL_NONE
    if status == "FAIL":
        return LEVEL_HOLD
    if status == "NOT_RUN" or reason_code == "PIN_DRIFT":
        return LEVEL_ABSTAIN
    if status == "BLOCKED":
        return LEVEL_NONE if row_class == "blocked_allowed" else LEVEL_ABSTAIN
    return LEVEL_NONE


def decide(rows: Iterable[tuple[str, str, Optional[str]]], changed_unattributed: int = 0) -> str:
    """The verdict for rows of (class, status, reason code) and the count of unattributed golden changes. HOLD wins over ABSTAINED_NO_DECISION."""
    level = LEVEL_HOLD if changed_unattributed > 0 else LEVEL_NONE
    for row_class, status, reason_code in rows:
        level = max(level, row_level(row_class, status, reason_code))
    return _LEVEL_TO_VERDICT[level]


def first_abstaining(rows: Sequence[tuple[str, str, str, Optional[str]]]) -> Optional[tuple[str, str, str, Optional[str]]]:
    """The first row, in the order given, that makes the verdict ABSTAINED_NO_DECISION. Rows are (criterion_id, class, status, reason code)."""
    for row in rows:
        if row_level(row[1], row[2], row[3]) == LEVEL_ABSTAIN:
            return row
    return None


def abstention_message(criterion_id: str, reason_code: str) -> str:
    """The exact SL10 section 5 message."""
    return ABSTAIN_MESSAGE.format(criterion_id=criterion_id, reason_code=reason_code)


def resolved_by(criterion_id: str, reason_code: str) -> str:
    """What resolves an abstention, by reason code (SL10 section 5)."""
    return RESOLVED_BY[reason_code].format(criterion_id=criterion_id)


def verdict_rank(verdict: str) -> int:
    """0 RELEASE, 1 ABSTAINED_NO_DECISION, 2 HOLD: a higher rank is a worse outcome."""
    return VERDICTS.index(verdict)
