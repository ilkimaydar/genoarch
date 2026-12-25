"""S19 to S04 (variant assessment): the reports a laboratory made earlier, for comparison with the current assessment.

S04 has no `prior_reports` slot (IFC01-X_S19S04: the word is absent from the S04 spec), so `S04PriorReport` is an integration shim, named after the
consumer. The class words of S19 are passed through exactly as the lab reported them: no table maps them to S04's words (UNVERIFIED which words S04 uses),
so none is invented. Nothing here classifies a variant.
"""
from __future__ import annotations

from typing import Optional

from genoarch_schema import TriageResult

from ._feeds import read_feed
from ._models import StrictModel
from .policy import AdapterAbstention

_KEYS = ("prior_reports",)


class S04PriorReport(StrictModel):
    """Integration shim: one earlier laboratory report of a variant, as S19 holds it (`feeds.s04.prior_reports`)."""

    variant_id: str
    gene: Optional[str]
    hgvs_g: Optional[str]
    hgvs_c: Optional[str]
    reported_class: str
    report_year: Optional[int]


class S04Feed(StrictModel):
    """What S19 hands S04: one prior-report row per prior test (an integration shim, because S04 has no input slot for them)."""

    prior_reports: list[S04PriorReport]
    abstention: Optional[AdapterAbstention] = None


def to_s04(result: TriageResult) -> S04Feed:
    """The earlier reports in the order S19 lists them, or an abstention when the intake is held."""
    feed, abstention = read_feed(result, "s04", _KEYS)
    if feed is None:
        return S04Feed(prior_reports=[], abstention=abstention)
    return S04Feed(prior_reports=[S04PriorReport(**row) for row in feed["prior_reports"]])
