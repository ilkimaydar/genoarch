"""A thin provenance emitter. Events go to any sink shaped like `genoarch_prov.ProvenanceLog.append`; no sink means no events.

A clock is required as soon as a sink is given, because the library never reads the wall clock. Event kinds are the ones `genoarch_prov` already knows.
"""

from __future__ import annotations

from typing import Any, Callable, Optional

Sink = Callable[..., Any]
Clock = Callable[[], str]


class Emitter:
    """Calls `sink(kind, run_id=, at=, stage=, **fields)`. The stage name matches the pattern genoarch_prov checks (lower case, digits, underscore)."""

    def __init__(self, sink: Optional[Sink], clock: Optional[Clock], run_id: str, stage: str) -> None:
        if sink is not None and clock is None:
            raise ValueError("a clock is required when a provenance sink is given (the library never reads the wall clock)")
        self.sink, self.clock, self.run_id, self.stage = sink, clock, run_id, stage

    def emit(self, kind: str, **fields: Any) -> None:
        if self.sink is not None and self.clock is not None:
            self.sink(kind, run_id=self.run_id, at=self.clock(), stage=self.stage, **fields)
