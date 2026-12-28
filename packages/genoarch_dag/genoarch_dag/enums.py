"""Closed vocabularies and the stage state machine table.

Statuses are exactly A10 section 2.3's nine (PENDING, READY, RUNNING, SUCCEEDED, ABSTAINED, SKIPPED, FAILED, BLOCKED, DENIED)
plus CANCELLING and CANCELLED from SF6 section 2 and 4.1. Run statuses are SF6's RunRecord list.
The transition table is this package's reading of SF6 section 4.1, section 7 and ``wes_to_platform_states.csv``; the README prints it.
"""
from __future__ import annotations

from enum import Enum


class StageStatus(str, Enum):
    PENDING = "PENDING"
    READY = "READY"
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    ABSTAINED = "ABSTAINED"
    SKIPPED = "SKIPPED"
    FAILED = "FAILED"
    BLOCKED = "BLOCKED"
    DENIED = "DENIED"
    CANCELLING = "CANCELLING"
    CANCELLED = "CANCELLED"


class RunStatus(str, Enum):
    RUNNING = "RUNNING"
    COMPLETE = "COMPLETE"
    PARTIAL = "PARTIAL"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class DeterminismClass(str, Enum):
    """SF6 section 4.5: exact (hash must match), tolerance (numeric bound), replay_stored_output (F5's term)."""

    EXACT = "exact"
    TOLERANCE = "tolerance"
    REPLAY_STORED_OUTPUT = "replay_stored_output"


class FailureClass(str, Enum):
    """SF6 section 2 StageRun.failure.class."""

    STAGE_ERROR = "stage_error"
    INFRASTRUCTURE = "infrastructure"
    PREEMPTED = "preempted"
    TIMEOUT = "timeout"


class Placement(str, Enum):
    """SF6 section 2 StageRun.placement."""

    T0_CLIENT = "t0_client"
    T1_API = "t1_api"
    T2_GPU = "t2_gpu"
    T3_JOB = "t3_job"


class AsofMode(str, Enum):
    """F5's AsOfResolution modes (SF5 section 2)."""

    EXACT = "exact"
    APPROXIMATE = "approximate"
    REFUSED = "refused"


class AbstentionReason(str, Enum):
    """A10 section 2.3 reasons minus ``licence_forbids`` and ``insufficient_credits``, which SF6 4.1 (2) moves to denial codes."""

    BELOW_THRESHOLD = "below_threshold"
    NO_EVIDENCE_FOUND = "no_evidence_found"
    AMBIGUOUS_MAPPING = "ambiguous_mapping"
    INPUT_OUT_OF_DOMAIN = "input_out_of_domain"
    UPSTREAM_ABSTAINED = "upstream_abstained"
    SEQUENCE_TOO_LONG = "sequence_too_long"


class SkipCode(str, Enum):
    """Why a stage is SKIPPED (SF6 CSV: optional upstream absent, branch not taken, cancelled upstream)."""

    INPUT_UNAVAILABLE = "input_unavailable"
    UPSTREAM_SKIPPED = "upstream_skipped"
    BRANCH_NOT_TAKEN = "branch_not_taken"
    CANCELLED = "cancelled"


class AttemptStatus(str, Enum):
    """Outcome of one execution try inside an attempt group."""

    SUCCEEDED = "SUCCEEDED"
    ABSTAINED = "ABSTAINED"
    FAILED = "FAILED"
    PREEMPTED = "PREEMPTED"
    CANCELLED = "CANCELLED"


class Verdict(str, Enum):
    """Per-stage replay verdicts."""

    IDENTICAL = "identical"
    WITHIN_TOLERANCE = "within_tolerance"
    STORED_OUTPUT_REREAD = "stored_output_reread"
    MISMATCH = "mismatch"
    REPLAY_IMPOSSIBLE = "replay_impossible"
    NOT_REPLAYED = "not_replayed"


S = StageStatus

TERMINAL_STATUSES: frozenset[StageStatus] = frozenset(
    {S.SUCCEEDED, S.ABSTAINED, S.SKIPPED, S.FAILED, S.BLOCKED, S.DENIED, S.CANCELLED}
)

# status -> the statuses it may move to. Terminal statuses map to the empty set.
ALLOWED_TRANSITIONS: dict[StageStatus, frozenset[StageStatus]] = {
    S.PENDING: frozenset({S.READY, S.SKIPPED, S.BLOCKED, S.ABSTAINED, S.CANCELLED}),
    S.READY: frozenset({S.RUNNING, S.SUCCEEDED, S.DENIED, S.CANCELLED}),
    S.RUNNING: frozenset({S.READY, S.SUCCEEDED, S.ABSTAINED, S.FAILED, S.CANCELLING}),
    S.CANCELLING: frozenset({S.CANCELLED, S.SUCCEEDED, S.ABSTAINED}),
    S.SUCCEEDED: frozenset(),
    S.ABSTAINED: frozenset(),
    S.SKIPPED: frozenset(),
    S.FAILED: frozenset(),
    S.BLOCKED: frozenset(),
    S.DENIED: frozenset(),
    S.CANCELLED: frozenset(),
}

# One line of meaning per status, charge rule from SF6 section 5 and SL06 4.6; the README table is generated from these.
STATUS_MEANING: dict[StageStatus, tuple[str, str]] = {
    S.PENDING: ("admitted; inputs not yet evaluated", "nothing reserved"),
    S.READY: ("inputs satisfied; waiting for dispatch, or for a retry after backoff", "hold released between attempts"),
    S.RUNNING: ("attempt in progress; a lease is held until timeout plus 60 s", "hold reserved"),
    S.SUCCEEDED: ("output written and hashed", "measured use settled"),
    S.ABSTAINED: ("ran and found nothing it can support, or an upstream stage abstained (terminal success)", "work done settled; propagated: 0"),
    S.SKIPPED: ("input unavailable, branch not taken, or upstream skipped or cancelled", "0"),
    S.FAILED: ("attempts exhausted or failure not retryable", "refunded in full"),
    S.BLOCKED: ("a required upstream is FAILED, DENIED or BLOCKED", "0"),
    S.DENIED: ("policy, pin or credit ceiling refused before work", "0; nothing was sent"),
    S.CANCELLING: ("cancel requested while an attempt was in progress", "measured use so far"),
    S.CANCELLED: ("cancel took effect; finished stages are kept", "measured use so far"),
}


def transitions_markdown() -> str:
    """The state table of the README: one row per status with its meaning, its charge rule and the statuses it may move to."""
    order = [S.PENDING, S.READY, S.RUNNING, S.CANCELLING, S.SUCCEEDED, S.ABSTAINED, S.SKIPPED, S.FAILED, S.BLOCKED, S.DENIED, S.CANCELLED]
    lines = ["| Status | Meaning | Charge | May move to |", "|---|---|---|---|"]
    for status in order:
        meaning, charge = STATUS_MEANING[status]
        targets = ", ".join(t.value for t in order if t in ALLOWED_TRANSITIONS[status]) or "(terminal)"
        lines.append(f"| {status.value} | {meaning} | {charge} | {targets} |")
    return "\n".join(lines)
