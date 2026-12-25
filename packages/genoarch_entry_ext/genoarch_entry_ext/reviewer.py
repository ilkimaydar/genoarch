"""The reviewer pass of F6c: grants, a daily quota and the donation hook (task SX2-11; OWNER SX2-D4 and OD-108).

DEFAULT_ASSUMED SX2-D4(b): a reviewer replays on their own free account, with public or synthetic input, five replays a day; the author may donate, but the
donation waits for a ledger transfer kind that SL06 lacks (SX2 section 10, SX2-D4). OD-108 (teams and workspaces) is named by the task row and its option
list was not read (UNVERIFIED); nothing here needs a workspace.

What a grant is: the SX2 specification does not define one, so this is a reading (UNVERIFIED). A grant says that one reviewer account may replay one sealed
record (by ``record_hash``), on one day or later. Without a grant the reviewer pass refuses with ``REVIEWER_NO_GRANT`` before the quota is touched; a refused
replay uses none of the day's count. The replay itself is ``genoarch_replay.ReplayGate.replay`` (case-derived runs still need a substitute input, and the
gate's own refusals pass through). The quota is the gate's own ``ReplayQuota`` at five a day.

The donation hook never moves a credit. ``donate`` answers ``DONATION_WAITS_FOR_TRANSFER_KIND`` and writes one audit row, so the missing ledger kind is visible
as a counted refusal, not hidden. Platform-paid replay (option c) and verify-only (option a) are not built here.

What this does not do: it opens no account, takes no payment and sends no message.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, Mapping, Optional, Set, Tuple

from genoarch_replay import ReplayGate, ReplayQuota, ReplayRequest, ReplayResult
from genoarch_replay.decisions import REPLAYS_PER_DAY

from .decisions import label
from .registry import UnifiedAuditLog

REVIEWER_REPLAYS_PER_DAY = REPLAYS_PER_DAY  # SX2-D4 option b: five a day
NO_GRANT = "REVIEWER_NO_GRANT"
DONATION_WAITS = "DONATION_WAITS_FOR_TRANSFER_KIND"
_TOKEN = re.compile(r"[A-Za-z0-9_.:\-]{1,64}")
_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
_HASH = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True)
class Grant:
    """One reviewer account may replay one sealed record from ``from_day`` (YYYY-MM-DD) on."""

    account: str
    record_hash: str
    from_day: str


@dataclass(frozen=True)
class ReviewerOutcome:
    """The result of one reviewer replay: a refusal code of this module, or the gate's result (which may itself be a refusal), with the labels."""

    refused: Optional[str]
    result: Optional[ReplayResult]
    used_today: int
    labels: Tuple[str, ...]

    @property
    def started(self) -> bool:
        return self.refused is None and self.result is not None and self.result.refused is None


@dataclass
class ReviewerPass:
    """Grants and the audit log around a ``ReplayGate``. The gate's quota is replaced by one at ``limit`` replays a day."""

    gate: ReplayGate
    log: UnifiedAuditLog
    limit: int = REVIEWER_REPLAYS_PER_DAY
    _grants: Set[Tuple[str, str]] = field(default_factory=set)
    _first_day: Dict[Tuple[str, str], str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.gate.quota = ReplayQuota(self.limit)

    def grant(self, grant: Grant) -> None:
        """Record a grant. Raises ValueError for a malformed account, hash or day."""
        if not _TOKEN.fullmatch(grant.account) or not _HASH.fullmatch(grant.record_hash) or not _DAY.fullmatch(grant.from_day):
            raise ValueError("a grant needs an account token, a 64-character record hash and a YYYY-MM-DD day")
        key = (grant.account, grant.record_hash)
        self._grants.add(key)
        self._first_day[key] = grant.from_day

    def replay(
        self, record: Mapping[str, Any], request: ReplayRequest, *, account: str, day: str, at: str, case_inputs: Optional[Mapping[str, Any]] = None
    ) -> ReviewerOutcome:
        """Replay for a reviewer. No grant (or a day before the grant) refuses with ``REVIEWER_NO_GRANT``, one audit row, no quota used."""
        marks = (label("SX2-D4"),)
        key = (account, request.record_hash)
        if key not in self._grants or day < self._first_day[key]:
            self.log.append("replay.start", at=at, actor_type="user", outcome="denied", code="no_grant", n="0")
            return ReviewerOutcome(NO_GRANT, None, self.gate.quota.used(account, day), marks)
        result = self.gate.replay(record, request, account=account, day=day, case_inputs=case_inputs)
        code = result.refused.code if result.refused is not None else "started"
        self.log.append(
            "replay.start", at=at, actor_type="user", outcome="denied" if result.refused is not None else "allowed", code=code[:60], n=str(len(result.stages))
        )
        return ReviewerOutcome(None, result, self.gate.quota.used(account, day), marks)

    def donate(self, author: str, reviewer: str, credits: int, *, at: str) -> Dict[str, Any]:
        """The donation hook: refused until SL06 has a ledger transfer kind. Moves nothing; writes one counted audit row."""
        for name, value in (("author", author), ("reviewer", reviewer)):
            if not _TOKEN.fullmatch(value):
                raise ValueError("%s must be a short token" % name)
        if isinstance(credits, bool) or not isinstance(credits, int) or credits < 1:
            raise ValueError("credits is a positive integer")
        seq = self.log.append("replay.start", at=at, actor_type="user", outcome="denied", code="donation_waits", n="0")
        return {"moved": False, "code": DONATION_WAITS, "audit_seq": seq, "labels": [label("SX2-D4")]}
