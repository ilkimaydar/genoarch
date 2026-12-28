"""Retention classes, case timers and the due list (SF1 backlog task 9; SF2 sections 4.3 and 7; `gov.retention_class` and `gov.case_retention` in the
SQL draft).

Pure and offline: no clock reads (the caller passes `stored_at` and `now`), no database, nothing is deleted here (`purge.py` deletes through stores the
caller passes). The per-case rule stays with the gate: a timer is created only when `genoarch_gov.check(record, "persistence", ...)` allows the number
of days, so the gate and the timer cannot drift apart (tests/test_retention.py proves it over many records).

Days. SF1 section 4: effective days are the lesser of the record's own days, the A10 tier cap and, under D-SF1-2 option b, 30. SF2 adds the registry class
(`real_case_30d`, `real_case_1y`, `real_case_3y`, `synthetic_case`); the lesser of all of them wins. DEFAULT_ASSUMED: D-SF2-3 option C and D-SF1-2 option a.

Spec conflicts (also in the README): SF1 section 4 caps R3 at 1,095 days while the SQL draft gives `synthetic_case` 3,650 days (the lesser, 1,095,
applies); the SQL
draft names its basis "D-SF2-1 option C" where SF2 section 4.3 calls the retention decision D-SF2-3 (this module follows section 4.3).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Iterable, Optional

import genoarch_gov as gov

from .constants import BACKUP_WINDOW_DAYS, POLICY_VERSION
from .settings import DEFAULT_SETTINGS, GovernanceSettings

TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
# name, days, kind of case. From `INSERT INTO gov.retention_class` in sf2_governance.draft.sql.
_ROWS = (("real_case_30d", 30, "real"), ("real_case_1y", 365, "real"), ("real_case_3y", 1095, "real"), ("synthetic_case", 3650, "synthetic"))
_DARK = {"real_case_1y", "real_case_3y"}  # dark-launched until a recorded IRB and counsel determination (SF2 D-SF2-3 option C)


class RetentionRefused(ValueError):
    """A timer cannot be started. `code` is a GOV_* code (GOV_RETENTION unless the gate says otherwise); the text never holds case content."""

    def __init__(self, code: str, reason: str) -> None:
        super().__init__(code + ": " + reason)
        self.code = code
        self.reason = reason


@dataclass(frozen=True)
class RetentionClass:
    name: str
    keep_days: int
    enabled: bool
    kind: str  # real or synthetic
    basis: str
    policy_version: str = POLICY_VERSION


class RetentionRegistry:
    """The four classes with `enabled` decided by D-SF2-3: A keeps everything 30 days, B enables every tier, C (default) dark-launches the 1-year and
    3-year classes."""

    def __init__(self, settings: GovernanceSettings = DEFAULT_SETTINGS) -> None:
        model = settings.case_retention_model
        rows = []
        for name, days, kind in _ROWS:
            if model == "A":
                days, enabled, basis = (30, name in ("real_case_30d", "synthetic_case"), "D-SF2-3 option A: strict discard, 30 days for everyone")
            elif model == "B":
                enabled, basis = True, "D-SF2-3 option B: tiered now"
            else:
                enabled = name not in _DARK
                basis = "D-SF2-3 option C: dark-launched until a recorded determination" if name in _DARK else "D-SF2-3 option C"
            rows.append(RetentionClass(name, days, enabled, kind, basis))
        self._rows = {row.name: row for row in rows}
        self.model = model

    def classes(self) -> tuple[RetentionClass, ...]:
        return tuple(self._rows[name] for name, _d, _k in _ROWS)

    def get(self, name: str) -> RetentionClass:
        """One class; an unknown name raises KeyError (nothing is guessed)."""
        return self._rows[name]

    def require_enabled(self, name: str) -> RetentionClass:
        """The class, or RetentionRefused when it is switched off under the chosen model."""
        row = self.get(name)
        if not row.enabled:
            raise RetentionRefused("GOV_RETENTION", "the class %s is not enabled under D-SF2-3 option %s" % (name, self.model))
        return row


@dataclass(frozen=True)
class CaseTimer:
    """The purge date of one stored case, with the hash of the governance record in force when it was stored."""

    case_id: str
    governance_hash: str
    registry_class: str
    sf1_class: str
    stored_at: datetime
    effective_days: int
    expires_at: datetime
    backup_clear_by: datetime
    legal_hold: bool
    policy_version: str

    def as_row(self) -> dict[str, Any]:
        """Plain data with times as text; the same timer always gives the same row."""
        return {
            "backup_clear_by": self.backup_clear_by.strftime(TIME_FORMAT),
            "case_id": self.case_id,
            "effective_days": self.effective_days,
            "expires_at": self.expires_at.strftime(TIME_FORMAT),
            "governance_hash": self.governance_hash,
            "legal_hold": self.legal_hold,
            "policy_version": self.policy_version,
            "registry_class": self.registry_class,
            "sf1_class": self.sf1_class,
            "stored_at": self.stored_at.strftime(TIME_FORMAT),
        }


def effective_days(record_days: int, class_days: int, *, tier_cap_days: Optional[int] = None, retention_model: str = "a") -> int:
    """The lesser of the record's days, the registry class days, the tier cap and (D-SF1-2 option b) 30."""
    values = [record_days, class_days]
    if tier_cap_days is not None:
        values.append(tier_cap_days)
    if retention_model == "b":
        values.append(30)
    return min(values)


def start_timer(
    record: Any,
    registry_class: str,
    stored_at: datetime,
    *,
    tier_cap_days: Optional[int] = None,
    profile: Any = None,
    registry: Optional[RetentionRegistry] = None,
    legal_hold: bool = False,
) -> CaseTimer:
    """Start the retention timer of a case stored on the server. Raises RetentionRefused when the record, the class or the gate says no."""
    registry = registry or RetentionRegistry()
    try:
        stored_at = gov.aware_utc(stored_at)
    except ValueError as error:
        raise RetentionRefused("GOV_UNKNOWN_ACTION", "the storage time is not a timezone-aware time") from error
    try:
        rec = gov.load_or_raise(record)
    except gov.RecordRejected as error:
        raise RetentionRefused(error.code.value, "the governance record is not usable") from error
    klass = registry.require_enabled(registry_class)
    profile_obj = gov.DeploymentProfile.from_any(profile) if profile is not None else gov.PUBLIC_PROFILE
    days = effective_days(rec.retention.purge_after_days, klass.keep_days, tier_cap_days=tier_cap_days, retention_model=profile_obj.retention_model)
    context: dict[str, Any] = {"where": "server", "ttl_days": days}
    if tier_cap_days is not None:
        context["tier_cap_days"] = tier_cap_days
    decision = gov.check(record, "persistence", context, profile_obj, now=stored_at)
    if not decision.allowed:
        raise RetentionRefused(decision.code.value if decision.code else "GOV_RETENTION", decision.reason)
    expires = stored_at + timedelta(days=days)
    return CaseTimer(
        rec.case_id, rec.audit.entry_hash, klass.name, rec.retention.retention_class, stored_at, days, expires,
        expires + timedelta(days=BACKUP_WINDOW_DAYS), bool(legal_hold), klass.policy_version,
    )  # fmt: skip


@dataclass(frozen=True)
class SweepPlan:
    """What a sweep at `now` would do: the timers that are due (purge), the ones past their date but held, and the count not yet due."""

    now: datetime
    due: tuple[CaseTimer, ...]
    held: tuple[CaseTimer, ...]
    not_due: int


def sweep_plan(timers: Iterable[CaseTimer], now: datetime) -> SweepPlan:
    """Sort timers into due, held and not due at `now`. Order is by expiry then case id, so the plan is repeatable."""
    moment = gov.aware_utc(now)
    due, held, waiting = [], [], 0
    for timer in sorted(timers, key=lambda t: (t.expires_at, t.case_id)):
        if timer.expires_at > moment:
            waiting += 1
        elif timer.legal_hold:
            held.append(timer)
        else:
            due.append(timer)
    return SweepPlan(moment, tuple(due), tuple(held), waiting)
