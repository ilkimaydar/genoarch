"""S19 to S01: terms, disease-source choice, context beside the input, and the two thresholds that are not one gate."""
import pytest
from genoarch_intake_ext import AdapterPolicy, to_s01
from genoarch_intake_ext.s01 import findings, universe_for_s01
from genoarch_phenotyping import findings_from_phenotype_terms

from ._helpers import example_models, held, triaged


def test_terms_follow_the_case_and_carry_the_excluded_flag():
    case, _intake, result = triaged()
    feed = to_s01(case, result)
    assert [(t.id, t.excluded) for t in feed.terms] == [(t.hpo_id, t.status == "excluded") for t in case.phenotype_terms]
    assert feed.abstention is None and feed.context is not None and feed.context.may_run is True


def test_the_findings_equal_those_step_1_builds_from_the_case_terms():
    case, _intake, result = triaged()
    assert findings(to_s01(case, result)) == findings_from_phenotype_terms(case.phenotype_terms)


def test_context_comes_from_the_feeds_and_is_not_part_of_the_term_list():
    case, _intake, result = example_models()
    context = to_s01(case, result).context
    assert context is not None
    assert (context.n_present, context.n_absent, context.onset_known, context.review_age_years) == (3, 1, False, 5)
    assert context.phenotype_source == "CLINICIAN_CODED"


def test_two_present_terms_are_thin_for_s19_but_s01_may_still_run():
    ops = [["set", "case.phenotype_terms", [{"hpo_id": "HP:0001250", "status": "present"}, {"hpo_id": "HP:0001263", "status": "present"}]]]
    case, _intake, result = triaged(*ops)
    context = to_s01(case, result).context
    assert context is not None and context.thin_phenotype is True and context.may_run is True


def test_a_case_with_enough_terms_is_not_thin():
    case, _intake, result = triaged()
    context = to_s01(case, result).context
    assert context is not None and context.thin_phenotype is False


def test_no_present_term_means_s01_may_not_run():
    ops = [["set", "case.phenotype_terms", [{"hpo_id": "HP:0001627", "status": "excluded"}]]]
    case, _intake, result = triaged(*ops)
    context = to_s01(case, result).context
    assert context is not None and context.may_run is False


def test_a_held_intake_passes_nothing_on():
    case, _intake, result = held()
    feed = to_s01(case, result)
    assert feed.terms == [] and feed.context is None and feed.abstention is not None and feed.abstention.code == "ADAPT_INTAKE_HELD"


@pytest.mark.parametrize(("universe", "expected"), [(["OMIM"], "omim"), (["OMIM", "ORPHA"], "all"), (["ORPHA"], "all"), (["DECIPHER", "OMIM", "ORPHA"], "all")])
def test_the_universe_maps_as_the_sketch_says_by_default(universe, expected):
    assert universe_for_s01(universe) == expected


def test_refusing_other_lists_changes_the_output():
    refuse = AdapterPolicy(other_universe_lists="REFUSE")
    assert universe_for_s01(["OMIM", "ORPHA"], refuse) is None
    assert universe_for_s01(["OMIM"], refuse) == "omim"
    case, _intake, result = triaged()
    feed = to_s01(case, result, refuse)
    assert feed.abstention is not None and feed.abstention.code == "ADAPT_UNIVERSE_LIST_NOT_MAPPED" and feed.terms == []


def test_a_summary_without_a_key_is_refused_not_defaulted():
    case, _intake, result = triaged()
    broken = result.model_copy(update={"feeds": result.feeds.model_copy(update={"s01": {"may_run": True}})})
    feed = to_s01(case, broken)
    assert feed.abstention is not None and feed.abstention.code == "ADAPT_FEED_SHAPE"
