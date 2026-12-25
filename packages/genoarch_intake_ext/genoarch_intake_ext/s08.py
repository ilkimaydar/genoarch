"""S19 to S08 (unsolved-case routing, step 8h): the watch baseline and, when asked, trigger events for the reanalysis registry.

S19 section 2: S08 receives report years, restart reasons, HIGH prior variants and the review year, as "watch baseline and re-intake trigger".
`genoarch_routing` leaves the event sources unbuilt (they need S19), so this module builds the events from the S19 ledger rows. S19 holds years only
(D-S19-2), while an S08 event carries an ISO date, so the date is an argument from the caller; nothing here reads a clock.

Two readings, both mine: ELAPSED_OVER_1Y becomes a `report_age` event and PHENOTYPE_UPDATED_SINCE_TEST a `phenotype_update` event; VARIANTS_REPORTED
becomes none (it is a reason to re-assess, not a reclassification event, and the registry ranks reclassification first). A gap that is only possibly over
a year (S19 section 4.2: never "over a year") becomes an event only when the caller asks (`include_possible`).
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Optional

from genoarch_schema import TriageResult

from ._feeds import read_feed
from ._models import StrictModel
from .policy import AdapterAbstention

_KEYS = ("baseline", "prior_variant_ids_high", "phenotype_review_year")
EVENT_KIND_OF_REASON = {"ELAPSED_OVER_1Y": "report_age", "PHENOTYPE_UPDATED_SINCE_TEST": "phenotype_update"}
POSSIBLE_REASON = "ELAPSED_POSSIBLY_OVER_1Y"


class S08Reason(StrictModel):
    """One reason S19 gives for restarting a stage, with the stage it names."""

    reason: str
    restart_stage: str


class S08TestBaseline(StrictModel):
    """The watch baseline for one prior test: its report year and the restart reasons that apply to it."""

    test_id: str
    report_year: Optional[int]
    restart_reasons: list[S08Reason]


class S08Baseline(StrictModel):
    """What S19 hands S08: per-test baselines, the ids of high-priority prior variants and the phenotype review year."""

    tests: list[S08TestBaseline]
    high_priority_variant_ids: list[str]
    phenotype_review_year: Optional[int]
    abstention: Optional[AdapterAbstention] = None


def to_s08(result: TriageResult) -> S08Baseline:
    """The watch baseline from `feeds.s08`, or an abstention when the intake is held."""
    feed, abstention = read_feed(result, "s08", _KEYS)
    if feed is None:
        return S08Baseline(tests=[], high_priority_variant_ids=[], phenotype_review_year=None, abstention=abstention)
    tests = [
        S08TestBaseline(test_id=row["test_id"], report_year=row["report_year"], restart_reasons=[S08Reason(**r) for r in row["rerun"]])
        for row in feed["baseline"]
    ]
    return S08Baseline(tests=tests, high_priority_variant_ids=list(feed["prior_variant_ids_high"]), phenotype_review_year=feed["phenotype_review_year"])


def trigger_events(baseline: S08Baseline, *, case_id: str, observed_on: str, include_possible: bool = False) -> list[Mapping[str, Any]]:
    """Validated `genoarch_routing` events, one per test and mapped reason, in the order of the baseline. `observed_on` is an ISO date from the caller."""
    from genoarch_routing.triggers import make_event

    kinds = dict(EVENT_KIND_OF_REASON)
    if include_possible:
        kinds[POSSIBLE_REASON] = "report_age"
    return [
        make_event(kinds[reason.reason], case_id, observed_on, "case", {"key": f"{test.test_id}:{reason.reason}"})
        for test in baseline.tests
        for reason in test.restart_reasons
        if reason.reason in kinds
    ]
