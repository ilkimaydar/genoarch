"""The input side of 1b: typed terms, the text path, the held-term rule and the confidence tables."""
from ext_helpers import FEBRILE, INTELLECT, MYOPIA, ONSET, SEIZURE, make_input
from genoarch_phenotyping import Finding
from genoarch_phenotyping_ext import confidence_tables, findings_for_case, findings_from_hpo_terms, gate_view_of_text
from genoarch_phenotyping_ext.inputs import final_id, text_is_usable

TEXT = "The child has seizures and intellectual disability. No myopia."


def test_typed_terms_become_findings_with_their_polarity():
    inp = make_input(hpo_terms=[{"id": SEIZURE}, {"id": MYOPIA, "excluded": True, "source": "phenopacket"}])
    assert findings_from_hpo_terms(inp.hpo_terms) == [Finding(SEIZURE), Finding(MYOPIA, excluded=True)]


def test_text_findings_join_typed_findings_and_duplicates_collapse(mini_proposer):
    inp = make_input(hpo_terms=[{"id": SEIZURE}], clinical_text=TEXT)
    s1a = mini_proposer.propose(TEXT)
    assert text_is_usable(s1a)
    ids = [f.id for f in findings_for_case(inp, s1a)]
    assert ids.count(SEIZURE) == 1 and INTELLECT in ids


def test_an_abstaining_text_adds_no_findings_but_keeps_the_typed_terms_open(mini_proposer):
    short = "Seizures."
    inp = make_input(hpo_terms=[{"id": INTELLECT}], clinical_text=short)
    s1a = mini_proposer.propose(short)
    assert s1a.abstain is not None and not text_is_usable(s1a)
    assert [f.id for f in findings_for_case(inp, s1a)] == [INTELLECT]
    assert gate_view_of_text(inp, s1a) is None  # direct term entry stays open (S01 section 7)


def test_an_abstaining_text_without_typed_terms_still_stops_the_gate(mini_proposer):
    short = "Seizures."
    inp = make_input(hpo_terms=[], clinical_text=short)
    s1a = mini_proposer.propose(short)
    assert gate_view_of_text(inp, s1a) is s1a and findings_for_case(inp, s1a) == []


def test_no_text_means_no_text_block(mini_proposer):
    inp = make_input()
    assert gate_view_of_text(inp, None) is None and not text_is_usable(None)


def test_a_typed_term_has_confidence_one_and_a_text_term_keeps_its_own(mini_engine, mini_normaliser, mini_proposer):
    inp = make_input(hpo_terms=[{"id": SEIZURE}], clinical_text=TEXT)
    s1a = mini_proposer.propose(TEXT)
    present, absent = confidence_tables(mini_engine, mini_normaliser, inp, s1a)
    assert present[SEIZURE] == 1.0
    text_conf = {t.id: t.conf for t in s1a.terms if t.assertion == "present"}
    assert present[INTELLECT] == text_conf[INTELLECT] < 1.0
    assert MYOPIA not in present


def test_a_term_held_for_review_has_no_confidence_until_it_is_accepted(mini_engine, mini_normaliser, mini_proposer):
    inp = make_input(hpo_terms=[], clinical_text=TEXT)
    s1a = mini_proposer.propose(TEXT)
    held = [t for t in s1a.terms if t.needs_review]
    assert held, "the text has a negated term, which is held for review"
    _present, absent = confidence_tables(mini_engine, mini_normaliser, inp, s1a)
    assert held[0].id not in absent
    _present, absent = confidence_tables(mini_engine, mini_normaliser, inp, s1a, accepted=[held[0].id])
    assert absent[held[0].id] == held[0].conf


def test_where_a_typed_and_a_text_term_agree_the_larger_confidence_stands(mini_engine, mini_normaliser, mini_proposer):
    inp = make_input(hpo_terms=[{"id": INTELLECT}], clinical_text=TEXT)
    present, _absent = confidence_tables(mini_engine, mini_normaliser, inp, mini_proposer.propose(TEXT))
    assert present[INTELLECT] == 1.0


def test_final_id_follows_alternative_forms_and_refuses_unknown_ids(mini_engine, mini_normaliser):
    assert final_id(mini_engine, mini_normaliser, "hp:0001250") == SEIZURE
    assert final_id(mini_engine, mini_normaliser, "HP:0001250") == SEIZURE
    assert final_id(mini_engine, mini_normaliser, "not an id") is None
    assert final_id(mini_engine, mini_normaliser, "HP:9999999") is None


def test_an_onset_term_is_a_finding_like_any_other_here():
    assert findings_from_hpo_terms(make_input(hpo_terms=[{"id": ONSET}]).hpo_terms) == [Finding(ONSET)]
    assert FEBRILE.startswith("HP:")
