"""SF6 run contract: `RunRequest`, `StageRun`, `RunRecord`, the status enums, and the GA4GH WES state mapping.

Sources: `SF6 - Workflow orchestration and reproducibility.md` section 2 (the three records), section 4.1 (five changes to A10's state
machine), `SF6_examples/wes_to_platform_states.csv` (the 11 WES states and their platform statuses, retry and charge rules),
`SF6_examples/synthetic_run_record.json` (seed range, tolerance, credits, container digest), `A10_platform_architecture.md` section 2.3 (the
nine stage statuses) and section 5.3 (refund rules), `SL06` section 4.6 (denial reasons and `resolves_with` actions).

SF6's synthetic run record does not follow the section 2 field list (for example its request holds `budget` and `case_ref`, not
`governance_id` and `ceiling_credits`), so the models follow section 2 and the example is used only for ranges and examples.
The GA4GH WES text itself was not read (UNVERIFIED): the 11 state names are taken from SF6's CSV.

Rules RN-01 to RN-11 tie a status to the fields it needs; each comes from the CSV or A10 as noted in RUN_RULES. No rule decides what a run's
overall status must be from its stages: no spec gives that mapping.
"""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Annotated, Literal, Optional, Union

from pydantic import Field, StrictBool, StrictFloat, StrictInt, StringConstraints, field_validator, model_validator
from pydantic_core import PydanticCustomError

from ._types import IsoDate, Quantity, Sha256Hex, Sha256Prefixed, StrictModel, Token, sorted_unique_list
from .governance import GovCode, GovernanceId
from .stage import Abstention, Detail, PinRef, ProviderName, ResolveWith, StageVersion, screen_detail

RUN_RULES: dict[str, str] = {
    "RN-01": "an abstention is present exactly when the stage status is ABSTAINED (WES COMPLETE row of the SF6 CSV)",
    "RN-02": "a denial is present exactly when the stage status is DENIED (SF6 section 2)",
    "RN-03": "a failure is present exactly when the stage status is FAILED (SF6 section 2)",
    "RN-04": "output_hash is present exactly when the stage status is SUCCEEDED or ABSTAINED (an abstention has a hashed output too)",
    "RN-05": "settled credits are zero unless the status is SUCCEEDED, ABSTAINED, CANCELLING or CANCELLED (A10 5.3: FAILED and DENIED refund in full)",
    "RN-06": "tolerance is present exactly when determinism_class is tolerance (a tolerance class states its tolerance)",
    "RN-07": "input_hash is required once a stage has a result: SUCCEEDED, ABSTAINED, FAILED or DENIED",
    "RN-08": "attempt is at least 1 once a worker has claimed the stage: RUNNING, SUCCEEDED, ABSTAINED or FAILED (A10 2.4)",
    "RN-09": "stage runs are distinct by (stage, attempt_group, attempt)",
    "RN-10": "a run that is not RUNNING has no stage still PENDING, READY, RUNNING or CANCELLING",
    "RN-11": "resource pins are distinct by pin_id",
}

# SL06 section 4.6 "Abstains": the typed reasons of an admission DENY. F1's GOV_* codes are the other named source of `denial.code`; SF6 also
# names "F6 codes" but lists none (UNVERIFIED), so the code field accepts any well-formed code and `denial_kind` says which source it is from.
SL06_DENY_REASONS: tuple[str, ...] = (
    "licence_forbids", "nc_attestation_required", "byok_missing", "terms_required", "insufficient_credits", "quota_exceeded", "scope_missing",
)

DenialCode = Annotated[str, StringConstraints(pattern=r"^[A-Za-z][A-Za-z0-9_.-]{2,63}$")]
RunId = Annotated[str, StringConstraints(pattern=r"^run_[0-9a-z]{8,26}$")]  # SF6 example `run_df3125029a50`; the width is my reading (UNVERIFIED)
AttemptGroup = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,32}$")]  # SF6 example `g1`
Seed = Annotated[StrictInt, Field(ge=0, lt=2**64)]  # SF6 example: seed = first 8 bytes of a SHA-256
EnvKey = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,31}$")]
EnvValue = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9 ._:+-]{0,63}$")]  # SF6 example: {"platform": "Linux", "python": "3.13.18"}


class StageStatus(str, Enum):
    """A10 2.3's nine statuses plus the two SF6 4.1 adds (CANCELLING, CANCELLED). ABSTAINED is a success state; DENIED is not a failure."""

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


NON_TERMINAL_STATUSES = frozenset({StageStatus.PENDING, StageStatus.READY, StageStatus.RUNNING, StageStatus.CANCELLING})


class RunStatus(str, Enum):
    """SF6 section 2 and A10 `run.status`."""

    RUNNING = "RUNNING"
    COMPLETE = "COMPLETE"
    PARTIAL = "PARTIAL"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class WesState(str, Enum):
    """The 11 GA4GH WES run states as SF6's CSV lists them (`RunState` of WES 1.1.0; the WES text was not read here)."""

    UNKNOWN = "UNKNOWN"
    QUEUED = "QUEUED"
    INITIALIZING = "INITIALIZING"
    RUNNING = "RUNNING"
    PAUSED = "PAUSED"
    COMPLETE = "COMPLETE"
    EXECUTOR_ERROR = "EXECUTOR_ERROR"
    SYSTEM_ERROR = "SYSTEM_ERROR"
    CANCELED = "CANCELED"
    CANCELING = "CANCELING"
    PREEMPTED = "PREEMPTED"


class Placement(str, Enum):
    """Where a stage runs (SF6 section 2): browser, thin API, GPU worker, batch job."""

    T0_CLIENT = "t0_client"
    T1_API = "t1_api"
    T2_GPU = "t2_gpu"
    T3_JOB = "t3_job"


class FailureClass(str, Enum):
    """SF6 section 2 `failure.class`."""

    STAGE_ERROR = "stage_error"
    INFRASTRUCTURE = "infrastructure"
    PREEMPTED = "preempted"
    TIMEOUT = "timeout"


StageDeterminism = Literal["exact", "tolerance", "replay_stored_output", "not_applicable"]  # the fourth value is used by SF6's example for a DENIED stage


def _rule(rule_id: str) -> PydanticCustomError:
    return PydanticCustomError(rule_id, RUN_RULES[rule_id])


def denial_kind(code: str) -> Literal["gov", "sl06", "other"]:
    """Which spec a denial code comes from: F1's GOV_* codes, SL06's admission reasons, or neither (F6 codes are not listed in SF6)."""
    if code in GovCode.__members__:
        return "gov"
    return "sl06" if code in SL06_DENY_REASONS else "other"


class Credits(StrictModel):
    """Credits held and booked for one stage (SF6 section 2; mirrors SL06 hold and settle). Non-negative numbers; A10 stores three decimals."""

    reserved: Quantity
    settled: Quantity


class Tolerance(StrictModel):
    """A relative tolerance for a `tolerance` stage (SF6 example: `{"rel": 1e-12}`)."""

    rel: Annotated[StrictFloat, Field(gt=0, le=1, allow_inf_nan=False)]


class Failure(StrictModel):
    """SF6 section 2 `failure?: { class, retryable }`; the JSON name of `failure_class` is `class`."""

    failure_class: FailureClass = Field(alias="class")
    retryable: StrictBool


class Denial(StrictModel):
    """SF6 section 2 `denial?: { code, resolves_with }`, plus the `detail` text the SF6 example shows.

    `resolves_with` may be empty: SF1 gives text for only some GOV_* codes. A denied stage is re-run as a new attempt group once
    `resolves_with` changes (SF6 4.1 change 4).
    """

    code: DenialCode
    detail: Optional[Detail] = None
    resolves_with: list[ResolveWith] = Field(default_factory=list, max_length=8)

    @field_validator("detail")
    @classmethod
    def _no_identifier_in_detail(cls, text: Optional[str]) -> Optional[str]:
        return None if text is None else screen_detail(text)


class RunRequest(StrictModel):
    """SF6 section 2 `RunRequest`. `byok` lists provider names only: the key itself travels with each call (F2 M1) and is never part of a record."""

    governance_id: GovernanceId
    profile_hash: Optional[Sha256Hex] = None
    stages: sorted_unique_list(Token, min_length=1, max_length=30)  # type: ignore[valid-type]
    knowledge_asof: Optional[IsoDate] = None
    ceiling_credits: Quantity
    byok: sorted_unique_list(ProviderName, max_length=10) = Field(default_factory=list)  # type: ignore[valid-type]

    @field_validator("knowledge_asof")
    @classmethod
    def _real_date(cls, value: Optional[str]) -> Optional[str]:
        if value is not None:
            datetime.strptime(value, "%Y-%m-%d")
        return value


class StageRun(StrictModel):
    """SF6 section 2 `StageRun`: one attempt of one stage in one run."""

    stage: Token
    version: StageVersion
    attempt_group: AttemptGroup
    attempt: Annotated[StrictInt, Field(ge=0, le=99)]
    status: StageStatus
    placement: Optional[Placement] = None
    failure: Optional[Failure] = None
    denial: Optional[Denial] = None
    abstention: Optional[Abstention] = None
    seed: Optional[Seed] = None
    determinism_class: StageDeterminism
    tolerance: Optional[Tolerance] = None
    container: Optional[Sha256Prefixed] = None
    input_hash: Optional[Sha256Hex] = None
    output_hash: Optional[Sha256Hex] = None
    credits: Credits

    @model_validator(mode="after")
    def _status_matches_fields(self) -> "StageRun":
        status = self.status
        if (self.abstention is not None) != (status is StageStatus.ABSTAINED):
            raise _rule("RN-01")
        if (self.denial is not None) != (status is StageStatus.DENIED):
            raise _rule("RN-02")
        if (self.failure is not None) != (status is StageStatus.FAILED):
            raise _rule("RN-03")
        if (self.output_hash is not None) != (status in (StageStatus.SUCCEEDED, StageStatus.ABSTAINED)):
            raise _rule("RN-04")
        paid = (StageStatus.SUCCEEDED, StageStatus.ABSTAINED, StageStatus.CANCELLING, StageStatus.CANCELLED)
        if self.credits.settled != 0 and status not in paid:
            raise _rule("RN-05")
        if (self.tolerance is not None) != (self.determinism_class == "tolerance"):
            raise _rule("RN-06")
        if self.input_hash is None and status in (StageStatus.SUCCEEDED, StageStatus.ABSTAINED, StageStatus.FAILED, StageStatus.DENIED):
            raise _rule("RN-07")
        if self.attempt < 1 and status in (StageStatus.RUNNING, StageStatus.SUCCEEDED, StageStatus.ABSTAINED, StageStatus.FAILED):
            raise _rule("RN-08")
        return self


class RunRecord(StrictModel):
    """SF6 section 2 `RunRecord`: the request, every stage attempt, the pins used and the environment. Rows keep the order given."""

    run_id: RunId
    status: RunStatus
    request: RunRequest
    stage_runs: list[StageRun] = Field(default_factory=list, max_length=300)
    resource_pins: list[PinRef] = Field(default_factory=list, max_length=200)
    environment: dict[EnvKey, EnvValue] = Field(default_factory=dict, max_length=16)

    @field_validator("resource_pins")
    @classmethod
    def _sorted_distinct_pins(cls, pins: list[PinRef]) -> list[PinRef]:
        ids = [p.pin_id for p in pins]
        if len(ids) != len(set(ids)):
            raise _rule("RN-11")
        return sorted(pins, key=lambda p: p.pin_id)

    @model_validator(mode="after")
    def _rows_are_consistent(self) -> "RunRecord":
        keys = [(r.stage, r.attempt_group, r.attempt) for r in self.stage_runs]
        if len(keys) != len(set(keys)):
            raise _rule("RN-09")
        if self.status is not RunStatus.RUNNING and any(r.status in NON_TERMINAL_STATUSES for r in self.stage_runs):
            raise _rule("RN-10")
        return self


# ---- GA4GH WES state mapping ------------------------------------------------------------------------------------------------


class WesMapping(StrictModel):
    """One row of `SF6_examples/wes_to_platform_states.csv`, kept as text so the table can be compared with the CSV."""

    wes_state: WesState
    platform_status: str
    failure_class: Optional[FailureClass]
    retry_rule: str
    charge_rule: str
    note: str


def _row(state: WesState, status: str, failure: Optional[FailureClass], retry: str, charge: str, note: str) -> WesMapping:
    return WesMapping(wes_state=state, platform_status=status, failure_class=failure, retry_rule=retry, charge_rule=charge, note=note)


_F = FailureClass
WES_STATE_TABLE: dict[WesState, WesMapping] = {
    row.wes_state: row
    for row in (
        _row(WesState.QUEUED, "READY", None, "none", "reservation held and nothing settled", "stage is waiting for a worker or a client lease"),
        _row(WesState.INITIALIZING, "RUNNING", None, "none", "accrues from RUNNING",
             "lease taken and the worker is preparing (image pull or input staging); heartbeat required"),
        _row(WesState.RUNNING, "RUNNING", None, "none", "accrues", "heartbeat extends lease_until; a missed heartbeat returns the stage to READY after expiry"),
        _row(WesState.PAUSED, "RUNNING", None, "none", "accrues",
             "platform offers no pause at R1; flag paused=true is recorded and the stage timeout still applies"),
        _row(WesState.COMPLETE, "SUCCEEDED or ABSTAINED", None, "none", "settle measured use",
             "the stage output decides: an Abstention object present means ABSTAINED; the engine cannot say this"),
        _row(WesState.EXECUTOR_ERROR, "FAILED", _F.STAGE_ERROR, "retry up to max_attempts only if the stage is declared idempotent", "refund in full",
             "task exited non-zero or its output failed schema validation"),
        _row(WesState.SYSTEM_ERROR, "FAILED", _F.INFRASTRUCTURE, "retry with backoff in the same attempt_group", "refund in full",
             "lease expired or worker lost or Space restart or Job start failure; Retry-After honoured for 429"),
        _row(WesState.CANCELING, "CANCELLING", None, "none", "settle measured use so far",
             "new transient stage status proposed by SF6 (A10 has no stage-level cancel status)"),
        _row(WesState.CANCELED, "CANCELLED", None, "no retry; the user starts a new run", "settle measured use so far",
             "new terminal stage status proposed by SF6; dependants become SKIPPED with reason cancelled"),
        _row(WesState.PREEMPTED, "READY then FAILED", _F.PREEMPTED, "requeue in the same attempt_group without consuming an attempt up to 3 times then FAILED",
             "refund in full", "the limit of 3 is an SF6 default to be tuned"),
        _row(WesState.UNKNOWN, "FAILED", _F.INFRASTRUCTURE, "probe status twice then FAILED", "refund in full", "raw engine state is kept in engine_state_raw"),
    )
}


class StageTransition(StrictModel):
    """The platform's reading of a WES state. `status` is None when nothing changes yet and the engine should be probed again."""

    status: Optional[StageStatus]
    failure: Optional[Failure] = None


def map_wes_state(
    state: Union[WesState, str],
    *,
    abstention_present: bool = False,
    idempotent: bool = False,
    preempt_requeues: int = 0,
    max_preempt_requeues: int = 3,
    unknown_probes: int = 0,
    max_unknown_probes: int = 2,
) -> StageTransition:
    """Map one WES state to a platform stage status by the rows of `WES_STATE_TABLE`.

    COMPLETE becomes ABSTAINED when the stage output holds an Abstention, else SUCCEEDED. PREEMPTED requeues (READY) until
    `max_preempt_requeues` requeues were used (SF6 default 3), then FAILED(preempted). UNKNOWN returns no status for the first
    `max_unknown_probes` probes, then FAILED(infrastructure). EXECUTOR_ERROR is retryable only when the stage is declared idempotent.
    """
    wes = WesState(state)
    if wes is WesState.QUEUED:
        return StageTransition(status=StageStatus.READY)
    if wes in (WesState.INITIALIZING, WesState.RUNNING, WesState.PAUSED):
        return StageTransition(status=StageStatus.RUNNING)
    if wes is WesState.COMPLETE:
        return StageTransition(status=StageStatus.ABSTAINED if abstention_present else StageStatus.SUCCEEDED)
    if wes is WesState.CANCELING:
        return StageTransition(status=StageStatus.CANCELLING)
    if wes is WesState.CANCELED:
        return StageTransition(status=StageStatus.CANCELLED)
    if wes is WesState.EXECUTOR_ERROR:
        return StageTransition(status=StageStatus.FAILED, failure=Failure(failure_class=FailureClass.STAGE_ERROR, retryable=idempotent))
    if wes is WesState.SYSTEM_ERROR:
        return StageTransition(status=StageStatus.FAILED, failure=Failure(failure_class=FailureClass.INFRASTRUCTURE, retryable=True))
    if wes is WesState.PREEMPTED:
        if preempt_requeues < max_preempt_requeues:
            return StageTransition(status=StageStatus.READY)
        return StageTransition(status=StageStatus.FAILED, failure=Failure(failure_class=FailureClass.PREEMPTED, retryable=False))
    if unknown_probes < max_unknown_probes:
        return StageTransition(status=None)
    return StageTransition(status=StageStatus.FAILED, failure=Failure(failure_class=FailureClass.INFRASTRUCTURE, retryable=True))
