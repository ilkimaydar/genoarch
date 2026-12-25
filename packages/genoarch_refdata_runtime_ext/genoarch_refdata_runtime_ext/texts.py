"""Message texts. SF5 section 5 (ASOF_NO_SNAPSHOT, REPLAY_IMPOSSIBLE) and SF6 section 5 (abstention, denial, failure) give the wording; nothing here
invents a message. A test scans every string literal of this package for the words the scope guard bars."""

from __future__ import annotations

import re
from typing import Any

from ._common import is_iso_date, is_sha256

ASOF_NO_SNAPSHOT = "ASOF_NO_SNAPSHOT"
REPLAY_IMPOSSIBLE = "REPLAY_IMPOSSIBLE"

# VER20-07 (second sentence): a value that is not one plain token of its kind is never put into the package's own sentence; a fixed placeholder stands in
# and repeats nothing (a caller that needs the value can log its digest). The id shape is the one of an id in the registry examples (letters, digits, . _ -).
SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.\-]{0,63}\Z")
NOT_AN_ID = "(not a resource id)"
NOT_A_RELEASE_ID = "(not a release id)"
NOT_A_DATE = "(not a date)"
NOT_A_DIGEST = "(not a digest)"

_NO_SNAPSHOT = "This run cannot be reproduced as of {asof}: no release of {resource} dated {rule_text} that day is held, so nothing was substituted. {clause}"
_CLAUSE_EARLIEST = "The earliest held release is dated {earliest}; choose that date or later, or supply an archived copy of {resource} released before it."
_CLAUSE_NO_HISTORY = "{resource} keeps no dated history; use a resource that does, or run without an as-of date."
_CLAUSE_UNREGISTERED = "{resource} has no registry row, so nothing about its releases is known; register it first."
_REPLAY = (
    "This stored run cannot be re-run exactly. {resource} release {release} is no longer available from its publisher and no copy is held. "
    "The stored result is unchanged. Supply a file whose SHA-256 starts {sha12}, or accept a new run on the nearest release, labelled approximate."
)
_ABSTAINED = "{stage} ran and found nothing it can support: {reason}. This is a result, not an error. Charged {n} credits. To go further: {next_action}."
_DENIED = "{stage} was not run: {code_text}. Nothing was sent or charged. To proceed: {resolves_with}."
_FAILED = "{stage} failed after {n} attempts ({class_text}). Not charged. Retry this step only; {k} other steps are kept."


def _id(value: Any, placeholder: str) -> str:
    return value if isinstance(value, str) and SAFE_ID.match(value) else placeholder


def _date(value: Any) -> str:
    return value if is_iso_date(value) else NOT_A_DATE


def rule_text(rule: str) -> str:
    """The words the spec uses for the two rules."""
    return "before" if rule == "strictly_before" else "on or before"


def no_snapshot_message(asof: str, resource: str, rule: str, *, earliest: str | None = None, reason: str = "no_dated_history") -> str:
    """The ASOF_NO_SNAPSHOT text (SF5 section 5): with an earliest held release, without dated history, or for an unregistered resource."""
    resource = _id(resource, NOT_AN_ID)
    asof = _date(asof)
    if reason == "unregistered_resource":
        clause = _CLAUSE_UNREGISTERED.format(resource=resource)
    elif earliest is not None:
        clause = _CLAUSE_EARLIEST.format(earliest=_date(earliest), resource=resource)
    else:
        clause = _CLAUSE_NO_HISTORY.format(resource=resource)
    return _NO_SNAPSHOT.format(asof=asof, resource=resource, rule_text=rule_text(rule), clause=clause)


def replay_impossible_message(resource: str, release: str, sha256: str) -> str:
    """The REPLAY_IMPOSSIBLE text (SF5 section 5), naming the first 12 characters of the pinned digest."""
    sha12 = sha256[:12] if is_sha256(sha256) else NOT_A_DIGEST
    return _REPLAY.format(resource=_id(resource, NOT_AN_ID), release=_id(release, NOT_A_RELEASE_ID), sha12=sha12)


def abstained_message(stage: str, reason: str, n: int, next_action: str) -> str:
    return _ABSTAINED.format(stage=stage, reason=reason, n=n, next_action=next_action)


def denied_message(stage: str, code_text: str, resolves_with: str) -> str:
    return _DENIED.format(stage=stage, code_text=code_text, resolves_with=resolves_with)


def failed_message(stage: str, n: int, class_text: str, k: int) -> str:
    return _FAILED.format(stage=stage, n=n, class_text=class_text, k=k)
