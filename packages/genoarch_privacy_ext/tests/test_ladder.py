"""F3-08: the ladder inputs g0 to g4 and the S08 generaliser interface."""

import json

import pytest
from genoarch_privacy import PrivacyRequest, assess, load_fixture_corpus, make_context, synthetic_label_table
from genoarch_privacy.fields import FieldView, plan_fields
from genoarch_privacy_ext.ladder import IC_CAP_BITS, LADDER, information_content, ladder_views, propose_generalisation

from ._helpers import load_fixture, toy_corpus

L1, L2, L3, L5, L6, L7, L8, L9 = (f"HP:100000{i}" for i in (1, 2, 3, 5, 6, 7, 8, 9))
ROOT = "HP:0000001"


def corpus_a():
    return toy_corpus([({L1, L2}, {"GENEA"}, None)] * 10 + [({L1, L3}, {"GENEB"}, None)] * 10 + [({L2, L3}, {"GENEA"}, None)] * 10 + [({L5}, set(), None)] * 10)


def test_information_content_is_log2_of_the_inverse_share():
    ic = information_content(corpus_a())
    assert ic[ROOT] == 0.0 and ic[L1] == 1.0 and ic[L5] == 2.0
    assert information_content(toy_corpus([])) == {}


def test_gene_is_dropped_first_when_that_clears_the_limit():
    p = propose_generalisation(corpus_a(), FieldView(terms=(L1,), genes=("GENEA",)), 0.05)
    assert (p.status, p.level, p.k_before, p.k_after, p.need) == ("proposed", "g1", 10, 20, 20)
    assert [(o.kind, o.source) for o in p.ops] == [("drop_gene", "GENEA")]
    assert p.what_leaves() == ["gene GENEA is not sent"]


def test_organ_system_level_replaces_each_term_by_its_class():
    p = propose_generalisation(corpus_a(), FieldView(terms=(L1, L2)), 0.05)
    assert (p.level, p.k_before, p.k_after) == ("g3", 10, 40)
    assert [(o.kind, o.source, o.targets) for o in p.ops] == [("replace_term", L1, (ROOT,)), ("replace_term", L2, (ROOT,))]
    assert p.released is not None and p.released.terms == (ROOT,)


def test_information_cap_is_a_parameter_that_changes_the_level():
    low = propose_generalisation(corpus_a(), FieldView(terms=(L1, L2)), 0.05, ic_cap_bits=0.5)
    assert low.level == "g2" and [(o.kind, o.source, o.targets) for o in low.ops] == [("replace_term", L1, (ROOT,)), ("replace_term", L2, (ROOT,))]
    assert propose_generalisation(corpus_a(), FieldView(terms=(L1, L2)), 0.05, ic_cap_bits=IC_CAP_BITS).level == "g3"


def test_no_change_when_the_view_already_clears():
    p = propose_generalisation(corpus_a(), FieldView(terms=(ROOT,)), 0.05)
    assert (p.status, p.level, p.ops, p.k_after) == ("no_change", "g0", (), 40)


def test_a_term_no_record_holds_has_unbounded_information_and_is_replaced_at_g2():
    p = propose_generalisation(corpus_a(), FieldView(terms=(L9,)), 0.05)
    assert (p.status, p.level, p.k_before, p.k_after) == ("proposed", "g2", 0, 40)
    assert [(o.kind, o.source, o.targets) for o in p.ops] == [("replace_term", L9, (ROOT,))]


def test_a_term_the_ontology_does_not_know_fails_closed_and_the_hints_say_what_helps():
    p = propose_generalisation(corpus_a(), FieldView(terms=("HP:7777777",)), 0.05, max_level="g4")
    assert (p.status, p.level, p.k_before, p.k_after, p.released) == ("none_clears", None, 0, None, None)
    assert p.resolves_with and "use a larger reference set" in p.resolves_with


def test_counts_only_level_is_reached_only_when_allowed():
    corpus = toy_corpus([({L5, L6}, set(), None)] * 25)
    view = FieldView(terms=("HP:7777771", "HP:7777772"))  # unknown to the ontology: no term-level view can match, only the count can
    assert propose_generalisation(corpus, view, 0.05).status == "none_clears"
    p = propose_generalisation(corpus, view, 0.05, max_level="g4")
    assert (p.level, p.k_after) == ("g4", 25)
    assert [(o.kind, o.targets) for o in p.ops] == [("counts_only", ("2",))]
    assert p.what_leaves() == ["only the number of terms (2) is sent"]


def test_an_empty_view_is_not_a_pass():
    assert propose_generalisation(corpus_a(), FieldView(), 0.05).status == "none_clears"


def test_validation_and_stamp():
    with pytest.raises(ValueError):
        propose_generalisation(corpus_a(), FieldView(terms=(L1,)), 0.07)
    with pytest.raises(ValueError):
        propose_generalisation(corpus_a(), FieldView(terms=(L1,)), 0.05, max_level="g9")
    d = propose_generalisation(corpus_a(), FieldView(terms=(L1,), genes=("GENEA",)), 0.05).to_dict()
    assert d["assumed"] == {"label": "DEFAULT_ASSUMED", "decisions": ["D-SF3-2"]}
    assert json.dumps(d, sort_keys=True) == json.dumps(d, sort_keys=True)


def test_every_level_is_listed_in_ladder_order():
    views = ladder_views(corpus_a(), FieldView(terms=(L1, L2), genes=("GENEA",)), 0.05)
    assert tuple(v.level for v in views) == LADDER
    assert views[0].genes == ("GENEA",) and all(v.genes == () for v in views[1:])
    assert views[4].terms == () and views[4].n_terms == 2


def test_the_proposal_agrees_with_what_assess_tells_the_user_for_the_spec_example():
    """Example B (a gene added to the example A terms): assess abstains as uncovered and names the level that would clear; the proposal names the same one."""
    ex = load_fixture("sf3_b_abstain_profile_uncovered")
    corpus = load_fixture_corpus()
    ctx = make_context(table=synthetic_label_table())
    report = assess(PrivacyRequest.model_validate(ex["request"]), corpus=corpus, context=ctx)
    assert report.abstain is not None and report.abstain.code == "PRIV_PROFILE_UNCOVERED"
    plan = plan_fields(ex["request"]["fields"], ex["request"]["dest"]["payload"])
    p = propose_generalisation(corpus, plan.view, ex["request"]["gov"]["reid_tau"])
    assert p.status == "proposed" and p.level == "g1"
    assert report.abstain.resolves_with[0] == "generalise: drop the gene (ladder g1)"
    assert p.k_before == 0 and p.k_after == 412
