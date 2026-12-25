"""SF6 4.1 edge rules, retry planning and upstream-error classes (task F6-01, the changes (3), (4) and (5) of section 4.1).

* Edge rules: each stage declares per input edge `on_upstream: skip | carry_forward | stop`, default skip (V01 F31). SF6 gives the three words and the default
  but not
  their consequences; the readings below are this package's and UNVERIFIED. `genoarch_dag` keeps abstention terminal everywhere (IMP02 decision 1, IFC04 TH15
  option a:
  no change to the runner), so these rules are a decision table for an adapter, not a change to the runner.
* Retry (4): only FAILED retries by hand, in the same attempt group and with the same seed; ABSTAINED or DENIED run again as a new attempt group, with a new
  seed,
  once `resolves_with` has changed.
* Upstream error (5): a 429 or 5xx after the last attempt is FAILED (infrastructure) with charge 0, never ABSTAINED `no_evidence_found`, which would claim a
  finding that
  was never made. Other 4xx statuses are not stated in SF6; they are `stage_error` here (UNVERIFIED).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

from genoarch_dag import derive_seed

ON_UPSTREAM = ("skip", "carry_forward", "stop")
DEFAULT_ON_UPSTREAM = "skip"
_GROUP = re.compile(r"^g([0-9]+)$")


@dataclass(frozen=True)
class EdgeDecision:
    """What a stage does when an upstream it reads ended without a usable output."""

    action: str  # run, run_with_marker, skip, stop_run, block
    stage_status: Optional[str]
    reason: str


def resolve_edge(rule: Optional[str], upstream_status: str) -> EdgeDecision:
    """Decision for one input edge. The rule matters when the upstream ABSTAINED or was SKIPPED; a FAILED, DENIED or BLOCKED upstream blocks the stage
    whatever the rule
    (the runner's own behaviour), and a CANCELLED upstream skips it."""
    rule = rule or DEFAULT_ON_UPSTREAM
    if rule not in ON_UPSTREAM:
        raise ValueError(f"on_upstream is one of {', '.join(ON_UPSTREAM)}")
    if upstream_status in ("SUCCEEDED",):
        return EdgeDecision("run", None, "upstream_succeeded")
    if upstream_status in ("FAILED", "DENIED", "BLOCKED"):
        return EdgeDecision("block", "BLOCKED", "upstream_" + upstream_status.lower())
    if upstream_status == "CANCELLED":
        return EdgeDecision("skip", "SKIPPED", "upstream_cancelled")
    if upstream_status in ("ABSTAINED", "SKIPPED"):
        reason = "upstream_" + upstream_status.lower()
        if rule == "skip":
            return EdgeDecision("skip", "SKIPPED", reason)
        if rule == "carry_forward":
            return EdgeDecision("run_with_marker", None, reason)
        return EdgeDecision("stop_run", "SKIPPED", reason)
    raise ValueError(f"no edge rule for upstream status {upstream_status!r}")


class RetryRefused(ValueError):
    """The retry is not allowed for this status; `code` says why."""

    def __init__(self, code: str, detail: str) -> None:
        self.code = code
        super().__init__(f"{code}: {detail}")


@dataclass(frozen=True)
class RetryPlan:
    attempt_group: str
    seed: int
    new_group: bool
    next_attempt: int


def next_attempt_group(group: str) -> str:
    """`g1` to `g2`. Any other form of group name is refused."""
    match = _GROUP.match(group)
    if not match:
        raise ValueError("attempt groups are named g1, g2, ...")
    return f"g{int(match.group(1)) + 1}"


def plan_retry(status: str, group: str, attempt: int, *, root_seed: int, run_id: str, stage: str, resolves_with_changed: bool = False) -> RetryPlan:
    """FAILED: same group, same seed, next attempt (manual retry). ABSTAINED or DENIED: a new group (new seed) only when `resolves_with` changed. Others:
    refused."""
    if status == "FAILED":
        return RetryPlan(group, derive_seed(root_seed, run_id, stage, group), False, attempt + 1)
    if status in ("ABSTAINED", "DENIED"):
        if not resolves_with_changed:
            raise RetryRefused("RETRY_RESOLVES_WITH_UNCHANGED", f"{status} runs again only once what it resolves with has changed")
        new = next_attempt_group(group)
        return RetryPlan(new, derive_seed(root_seed, run_id, stage, new), True, 1)
    raise RetryRefused("RETRY_NOT_APPLICABLE", f"a {status} stage is not retried")


@dataclass(frozen=True)
class UpstreamOutcome:
    status: str
    failure_class: Optional[str]
    retry: bool
    charge: int
    reason: str


def classify_upstream(http_status: int, *, attempts_left: int) -> UpstreamOutcome:
    """A 429 or 5xx retries while attempts remain and then ends FAILED (infrastructure) with charge 0 (never ABSTAINED); a success is SUCCEEDED."""
    if 200 <= http_status < 300:
        return UpstreamOutcome("SUCCEEDED", None, False, 0, "ok")
    if http_status == 429 or 500 <= http_status < 600:
        if attempts_left > 0:
            return UpstreamOutcome("RUNNING", "infrastructure", True, 0, "retry_with_backoff")
        return UpstreamOutcome("FAILED", "infrastructure", False, 0, "upstream_unavailable_after_last_attempt")
    return UpstreamOutcome("FAILED", "stage_error", False, 0, "upstream_client_error")
