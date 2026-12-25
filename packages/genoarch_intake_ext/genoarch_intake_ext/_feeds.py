"""One reader for the six summaries (`feeds`) of an S19 result, so every adapter fails closed the same way."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Optional

from genoarch_schema import TriageResult

from .policy import AdapterAbstention, abstain


def read_feed(result: TriageResult, name: str, keys: Sequence[str]) -> tuple[Optional[Mapping[str, Any]], Optional[AdapterAbstention]]:
    """The summary `feeds.<name>` with the keys the adapter reads, or an abstention.

    A result on HOLD passes nothing on (S19 section 2: HOLD means no stage runs), and a summary without a key it must have is refused, never defaulted.
    """
    if result.verdict == "HOLD":
        return None, abstain("ADAPT_INTAKE_HELD")
    feed: Mapping[str, Any] = getattr(result.feeds, name)
    if any(key not in feed for key in keys):
        return None, abstain("ADAPT_FEED_SHAPE")
    return feed, None
