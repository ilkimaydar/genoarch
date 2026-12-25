"""S19 to S03: the ancestry source map, the refusal that needs an owner choice, and what travels beside the input."""
import pytest
from genoarch_annotate.inputs import Ancestry
from genoarch_intake_ext import AdapterPolicy, to_s03
from genoarch_intake_ext.s03 import ANCESTRY_SOURCE_OF, ancestry_for_s03, ancestry_source

from ._helpers import example_models, held, triaged


@pytest.mark.parametrize(("status", "word"), [("DECLARED_SELF", "self"), ("NOT_DECLARED", "unknown"), ("DECLINED", "unknown")])
def test_the_sketch_map_gives_s03_words(status, word):
    assert ancestry_source(status) == word and ANCESTRY_SOURCE_OF[status] == word


def test_a_lab_derived_statement_is_refused_by_default_with_a_code():
    assert ancestry_source("DECLARED_FROM_LAB") is None
    case, _intake, result = example_models()
    feed = to_s03(result)
    assert feed.ancestry_source is None and feed.family is None and feed.abstention is not None
    assert feed.abstention.code == "ADAPT_ANCESTRY_FROM_LAB_UNMAPPED"


def test_the_other_policy_value_passes_the_lab_statement_as_unknown():
    policy = AdapterPolicy(ancestry_from_lab="AS_UNKNOWN")
    assert ancestry_source("DECLARED_FROM_LAB", policy) == "unknown"
    _case, _intake, result = example_models()
    feed = to_s03(result, policy)
    assert feed.ancestry_source == "unknown" and feed.abstention is None and feed.family is not None


def test_family_flags_and_prior_negative_ids_follow_the_feeds():
    _case, _intake, result = triaged()
    feed = to_s03(result)
    summary = result.feeds.s03
    assert feed.ancestry_source == "self"
    keys = ("parents_available", "affected_relatives", "parental_consanguinity", "pedigree")
    assert feed.family is not None and feed.family.model_dump() == {k: summary[k] for k in keys}
    assert feed.prior_negative_test_ids == summary["prior_negative_test_ids"] == ["T01"]  # the exome read genome-wide is a strong negative; the array is not


def test_the_ancestry_record_has_a_source_and_no_invented_weights():
    _case, _intake, result = triaged()
    record = ancestry_for_s03(to_s03(result))
    assert isinstance(record, Ancestry) and record.source == "self" and dict(record.weights) == {}


def test_an_abstained_feed_has_no_ancestry_record():
    _case, _intake, result = example_models()
    assert ancestry_for_s03(to_s03(result)) is None


def test_a_held_intake_passes_nothing_on():
    _case, _intake, result = held()
    feed = to_s03(result)
    assert feed.abstention is not None and feed.abstention.code == "ADAPT_INTAKE_HELD" and feed.prior_negative_test_ids == []
