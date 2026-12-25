"""S19 to S04: earlier reports as the lab wrote them, with no mapping of class words and no classification."""
from genoarch_intake_ext import to_s04

from ._helpers import example_models, held, triaged


def test_prior_reports_equal_the_feeds_rows_in_order():
    _case, _intake, result = example_models()
    feed = to_s04(result)
    assert [r.model_dump() for r in feed.prior_reports] == result.feeds.s04["prior_reports"]
    assert [r.variant_id for r in feed.prior_reports] == ["V01", "V02", "V03"]


def test_class_words_and_years_are_passed_through_unchanged():
    _case, intake, result = example_models()
    feed = to_s04(result)
    assert [r.reported_class for r in feed.prior_reports] == [v.reported_class for v in intake.prior_variants]
    assert {r.report_year for r in feed.prior_reports} == {2014}


def test_a_case_with_no_reported_variant_has_an_empty_list_and_no_abstention():
    _case, _intake, result = triaged()
    feed = to_s04(result)
    assert feed.prior_reports == [] and feed.abstention is None


def test_a_held_intake_passes_nothing_on():
    _case, _intake, result = held()
    feed = to_s04(result)
    assert feed.prior_reports == [] and feed.abstention is not None and feed.abstention.code == "ADAPT_INTAKE_HELD"
