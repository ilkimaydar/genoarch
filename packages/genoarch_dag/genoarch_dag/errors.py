"""Exceptions raised by the orchestrator and exceptions that stage functions raise to classify a failure (SF6 section 2)."""
from __future__ import annotations

from .enums import FailureClass


class DagError(Exception):
    """Base class for orchestrator errors that are programming or configuration mistakes."""


class RegistryError(DagError):
    """A stage declaration is invalid or conflicts with another one."""


class DuplicateStageError(RegistryError):
    """Two stages share a name."""


class DuplicateProducerError(RegistryError):
    """Two stages declare the same output artifact, so the dependency edge would be ambiguous."""


class UnknownStageError(DagError):
    """A requested stage name is not in the registry."""


class PlanError(DagError):
    """Base class for planning failures."""


class CycleError(PlanError):
    """The requested stages contain a dependency cycle; ``cycle`` names it, first stage repeated at the end."""

    def __init__(self, cycle: list[str]) -> None:
        super().__init__("dependency cycle: " + " -> ".join(cycle))
        self.cycle = cycle


class ArtifactConflictError(PlanError):
    """An artifact is both supplied by the case and produced by a stage that is in the plan."""


class UnavailableInputsError(PlanError):
    """A strict plan was requested but some stages cannot run because their inputs are unavailable."""

    def __init__(self, skipped: list[str]) -> None:
        super().__init__("inputs unavailable for: " + ", ".join(skipped))
        self.skipped = skipped


class IllegalTransition(DagError):
    """A stage status change that the state machine does not allow."""


class LedgerError(DagError):
    """Base class for credit ledger errors."""


class InsufficientCredits(LedgerError):
    """A reservation would pass the run ceiling."""

    def __init__(self, requested: int, spent: int, held: int, ceiling: int) -> None:
        super().__init__(f"reserve of {requested} credits would pass the ceiling of {ceiling} ({spent} spent, {held} held)")
        self.requested, self.spent, self.held, self.ceiling = requested, spent, held, ceiling


class UnknownHold(LedgerError):
    """The hold id was never issued by this ledger."""


class HoldClosed(LedgerError):
    """The hold was already settled or refunded."""


class BlobMissing(DagError):
    """No stored value has this digest."""


class BlobCorrupt(DagError):
    """Stored bytes no longer hash to the name they are stored under."""


class ReplayError(DagError):
    """A replay was requested with arguments that make it meaningless (for example a different as-of date)."""


class StageFailure(Exception):
    """Raised by a stage function to report a classified failure. Plain exceptions count as ``stage_error``."""

    failure_class: FailureClass = FailureClass.STAGE_ERROR

    def __init__(self, message: str = "", *, code: str | None = None) -> None:
        super().__init__(message)
        self.code = code


class InfrastructureError(StageFailure):
    """Worker lost, Space restarted, upstream 429 or 5xx after the platform's own attempts: retryable, refunded (SF6 CSV SYSTEM_ERROR)."""

    failure_class = FailureClass.INFRASTRUCTURE

    def __init__(self, message: str = "", *, code: str | None = None, retry_after_s: float | None = None) -> None:
        super().__init__(message, code=code)
        self.retry_after_s = retry_after_s


class PreemptedError(StageFailure):
    """The worker was preempted: requeue in the same attempt group without consuming an attempt (SF6 CSV PREEMPTED)."""

    failure_class = FailureClass.PREEMPTED


class StageTimeoutError(StageFailure):
    """The stage reports that it ran out of time (the runner also detects overruns against ``timeout_s`` itself)."""

    failure_class = FailureClass.TIMEOUT


class StageCancelled(Exception):
    """Raised by a stage that noticed the cancel request and stopped; ``credits_used`` is the measured use so far."""

    def __init__(self, message: str = "cancelled", *, credits_used: int = 0) -> None:
        super().__init__(message)
        self.credits_used = credits_used
