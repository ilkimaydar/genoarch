"""S19 to S08: the watch baseline and the trigger events, checked against the real registry of `genoarch_routing`."""
import pytest
from genoarch_intake_ext import to_s08, trigger_events
from genoarch_intake_ext.s08 import EVENT_KIND_OF_REASON
from genoarch_routing.common import RoutingError
from genoarch_routing.triggers import ingest, restart_stage, validate_event

from ._helpers import example_models, held, triaged

CASE_ID = "case_synth00002"


def test_the_baseline_follows_the_feeds():
    _case, _intake, result = example_models()
    baseline = to_s08(result)
    assert [(t.test_id, t.report_year) for t in baseline.tests] == [("T01", 2014), ("T02", 2019)]
    assert baseline.high_priority_variant_ids == result.feeds.s08["prior_variant_ids_high"]
    assert baseline.phenotype_review_year == 2021


def test_events_are_valid_and_the_registry_logs_every_one():
    _case, _intake, result = example_models()
    events = trigger_events(to_s08(result), case_id=CASE_ID, observed_on="2026-12-25")
    for event in events:
        validate_event(event)
        assert event["observed_on"] == "2026-12-25" and event["case_id"] == CASE_ID and event["scope"] == "case"
    logged, duplicates, ignored = ingest(events)
    assert (len(logged), duplicates, ignored) == (len(events), 0, 0) and len({e["event_id"] for e in events}) == len(events)


def test_the_registry_restart_stage_agrees_with_the_stage_s19_gave_the_reason():
    _case, _intake, result = example_models()
    baseline = to_s08(result)
    stages = {(t.test_id, r.reason): r.restart_stage for t in baseline.tests for r in t.restart_reasons}
    events = trigger_events(baseline, case_id=CASE_ID, observed_on="2026-12-25")
    assert events
    for event in events:
        test_id, reason = event["source"]["key"].split(":")
        assert restart_stage(event) == stages[(test_id, reason)] and event["kind"] == EVENT_KIND_OF_REASON[reason]


def test_a_reported_variants_reason_makes_no_event():
    _case, _intake, result = example_models()
    keys = [e["source"]["key"] for e in trigger_events(to_s08(result), case_id=CASE_ID, observed_on="2026-12-25")]
    assert keys and not any(k.endswith("VARIANTS_REPORTED") for k in keys)


def test_a_gap_that_is_only_possibly_over_a_year_makes_an_event_only_when_asked():
    case, _intake, result = triaged(["set", "case.prior_tests.0.report_year", 2025])  # one calendar year before the intake year: POSSIBLY_GT_1Y
    baseline = to_s08(result)
    assert any(r.reason == "ELAPSED_POSSIBLY_OVER_1Y" for t in baseline.tests for r in t.restart_reasons)
    plain = trigger_events(baseline, case_id=CASE_ID, observed_on="2026-12-25")
    asked = trigger_events(baseline, case_id=CASE_ID, observed_on="2026-12-25", include_possible=True)
    assert len(asked) == len(plain) + 1 and not any(e["source"]["key"].endswith("POSSIBLY_OVER_1Y") for e in plain)
    del case


def test_a_date_that_is_not_an_iso_date_is_refused_by_the_registry():
    _case, _intake, result = example_models()
    with pytest.raises(RoutingError):
        trigger_events(to_s08(result), case_id=CASE_ID, observed_on="25 December 2026")


def test_a_held_intake_passes_nothing_on():
    _case, _intake, result = held()
    baseline = to_s08(result)
    assert baseline.tests == [] and baseline.abstention is not None and trigger_events(baseline, case_id=CASE_ID, observed_on="2026-12-25") == []
