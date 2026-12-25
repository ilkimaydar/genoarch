"""Wire the gate into stage functions and the stage runner (SF1 backlog task 4, the wiring half; the CI grep half is `genoarch_gov/scripts/check_gov_calls.py`).

`StageGate.run` asks `genoarch_gov.check` before it runs a function and runs the function only on allow or allow_with_conditions. A denial or a needs_human
stops the call; the outcome carries the decision (code, plain message, `resolves_with`), and the function is not called. A record that cannot be read is a
denial (GOV_NO_RECORD). `genoarch_resources.resource` is declaration only ("the decorated function is returned unchanged"), so the gate reads the
declared register ids with `resources_of` and puts them in the outcome; it does not enforce licences itself (the `licence_use` action does).

`genoarch_resources` imports an HTTP client when it loads, so it is imported lazily, only when a gated function carries a declaration; importing this
module loads no network library of its own.
"""

from __future__ import annotations

import functools
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable, Mapping, Optional

import genoarch_gov as gov

from .audit import AuditSink


@dataclass(frozen=True)
class GateOutcome:
    """Whether the function ran, the gate's decision, the function's value (None when it did not run) and the register ids the function declared."""

    ran: bool
    decision: gov.Decision
    value: Any
    resources: tuple[str, ...]


def declared_resources(fn: Callable[..., Any]) -> tuple[str, ...]:
    """The register ids a function declared with `@resource`; none when it declared nothing."""
    if not hasattr(fn, "__genoarch_resources__"):
        return ()
    from genoarch_resources import resources_of  # lazy: the package loads an HTTP client on import

    return tuple(resources_of(fn))


class StageGate:
    """Holds the three things every gate call needs: where records come from, the deployment profile, and the clock."""

    def __init__(
        self,
        record_source: Callable[[str], Any],
        *,
        clock: Callable[[], datetime],
        profile: Any = None,
        audit: Optional[AuditSink] = None,
        request_ids: Optional[Callable[[], str]] = None,
    ) -> None:
        self._source = record_source
        self._clock = clock
        self._profile = profile
        self._audit = audit
        self._request_ids = request_ids

    def check(self, case_id: str, action: str, ctx: Optional[Mapping[str, Any]] = None) -> gov.Decision:
        """The gate's decision for one action on one case. A source that raises or returns nothing is a denial."""
        try:
            record = self._source(case_id)
        except Exception:  # noqa: BLE001 - an unreadable record is a denial
            record = None
        decision = gov.check(record, action, dict(ctx or {}), self._profile, now=self._clock())
        if not decision.allowed and self._audit is not None and self._request_ids is not None:
            try:
                self._audit.append(
                    actor_type="system", actor_id=None, action="auth.denied", object_type="governance_record", object_id=decision.governance_hash,
                    case_id=case_id, outcome="denied", request_id=self._request_ids(),
                    detail={"reason": decision.code.value if decision.code else "GOV_UNKNOWN"},
                )  # fmt: skip
            except Exception:  # noqa: BLE001 - the denial stands whether or not its row was written
                pass
        return decision

    def run(self, case_id: str, action: str, ctx: Optional[Mapping[str, Any]], fn: Callable[..., Any], *args: Any, **kwargs: Any) -> GateOutcome:
        """Check, then call `fn(*args, **kwargs)` only when the decision allows it."""
        decision = self.check(case_id, action, ctx)
        resources = declared_resources(fn)
        if not decision.allowed:
            return GateOutcome(False, decision, None, resources)
        return GateOutcome(True, decision, fn(*args, **kwargs), resources)

    def guard(self, action: str, ctx: Optional[Callable[..., Mapping[str, Any]]] = None) -> Callable[[Callable[..., Any]], Callable[..., GateOutcome]]:
        """A decorator for stage functions whose first argument is the case id. `ctx(case_id, *args, **kwargs)` builds the gate context."""

        def decorate(fn: Callable[..., Any]) -> Callable[..., GateOutcome]:
            @functools.wraps(fn)
            def wrapper(case_id: str, *args: Any, **kwargs: Any) -> GateOutcome:
                context = ctx(case_id, *args, **kwargs) if ctx is not None else {}
                return self.run(case_id, action, context, fn, case_id, *args, **kwargs)

            return wrapper

        return decorate
