"""1b tests: what `Normaliser` does around `prepare()`, on the mini fixture (always) and on the shipped index."""
import pytest
from genoarch_core.ontology import normalize_hpo_id
from genoarch_phenotyping import Finding, Normaliser, ReplacedBy, findings_from_phenotype_terms, findings_from_s1a
from genoarch_phenotyping import constants as C
from genoarch_schema import PhenotypeTerm

SEIZURE, FEBRILE, FOCAL, ID, MYOPIA, LENS, ARACHNO = "HP:0001250", "HP:0002373", "HP:0007359", "HP:0001249", "HP:0000545", "HP:0001083", "HP:0001166"


def codes(result):
    return sorted((f.id, f.code) for f in result.flags)


def chain(length, end=SEIZURE):
    """A synthetic replaced-by chain HP:0100001 -> ... -> `end` with `length` hops."""
    ids = [f"HP:01{n:05d}" for n in range(1, length + 1)]
    return ReplacedBy({a: b for a, b in zip(ids, [*ids[1:], end])}), ids[0]


# ----------------------------------------------------------------------------------------------------------------- the prepare() contract
def test_the_profile_equals_what_prepare_alone_gives_on_the_same_input(mini_engine, mini_normaliser):
    present, absent = [FEBRILE, SEIZURE, ID], [MYOPIA]
    result = mini_normaliser.normalise([Finding(i) for i in present] + [Finding(i, excluded=True) for i in absent])
    prepared = mini_engine.prepare(present, absent)
    ids = mini_engine.kb.term_ids
    assert result.present == [ids[i] for i in prepared["present_used"]]
    assert result.absent == [ids[i] for i in prepared["absent_used"]]


def test_the_profile_equals_prepare_on_the_shipped_index_too(real_engine, real_normaliser):
    present, absent = ["HP:0002373", "HP:0001250", "HP:0001263", "HP:0001252"], ["HP:0000252", "HP:0000118"]
    result = real_normaliser.normalise([Finding(i) for i in present] + [Finding(i, excluded=True) for i in absent])
    prepared = real_engine.prepare(present, absent)
    ids = real_engine.kb.term_ids
    assert result.present == [ids[i] for i in prepared["present_used"]] and result.absent == [ids[i] for i in prepared["absent_used"]]


def test_a_present_ancestor_folds_into_its_most_specific_present_term(mini_normaliser):
    result = mini_normaliser.normalise([Finding(SEIZURE), Finding(FEBRILE), Finding(FOCAL)])
    assert result.present == [FEBRILE, FOCAL]
    assert sorted((f.from_, f.into) for f in result.folded) == [(SEIZURE, FEBRILE), (SEIZURE, FOCAL)]


def test_an_absent_term_implied_by_a_present_one_is_dropped_with_a_flag(mini_normaliser):
    result = mini_normaliser.normalise([Finding(FEBRILE), Finding(SEIZURE, excluded=True)])
    assert result.present == [FEBRILE] and result.absent == [] and (SEIZURE, "absent_implied_by_present") in codes(result)
    assert result.abstain is None


def test_the_most_general_absent_term_is_kept_and_the_rest_flagged(mini_normaliser):
    result = mini_normaliser.normalise([Finding(MYOPIA), Finding(SEIZURE, excluded=True), Finding(FEBRILE, excluded=True)])
    assert result.absent == [SEIZURE] and (FEBRILE, "absent_folded") in codes(result)


def test_duplicates_are_removed(mini_normaliser):
    result = mini_normaliser.normalise([Finding(SEIZURE), Finding("hp:1250"), Finding("HP_0001250")])
    assert result.present == [SEIZURE]


# ---------------------------------------------------------------------------------------------------------------------- ids and chains
def test_an_alternative_id_maps_to_the_current_id_with_a_flag(mini_normaliser):
    result = mini_normaliser.normalise([Finding("HP:0009999")])
    assert result.present == [LENS] and (LENS, "obsolete_mapped") in codes(result)


def test_an_obsolete_id_the_index_knows_maps_to_its_replacement(mini_normaliser):
    result = mini_normaliser.normalise([Finding("HP:0000999")])
    assert result.present == [SEIZURE] and (SEIZURE, "obsolete_mapped") in codes(result)


@pytest.mark.parametrize("hops", [1, 3, 5])
def test_a_replaced_by_chain_of_up_to_five_hops_is_followed(mini_engine, hops):
    table, start = chain(hops)
    result = Normaliser(mini_engine, replaced_by=table).normalise([Finding(start)])
    assert result.present == [SEIZURE] and (SEIZURE, "obsolete_mapped") in codes(result) and result.unresolved == []


@pytest.mark.parametrize("hops", [6, 9])
def test_a_chain_longer_than_five_hops_is_an_error_with_a_reason_code(mini_engine, hops):
    table, start = chain(hops)
    result = Normaliser(mini_engine, replaced_by=table).normalise([Finding(start), Finding(MYOPIA)])
    assert result.present == [MYOPIA] and result.unresolved == [start] and (start, "replaced_chain_too_long") in codes(result)


def test_the_hop_limit_is_the_spec_value():
    assert C.MAX_REPLACED_BY_HOPS == 5


def test_a_replaced_by_cycle_is_an_error(mini_engine):
    table = ReplacedBy({"HP:0100001": "HP:0100002", "HP:0100002": "HP:0100001"})
    result = Normaliser(mini_engine, replaced_by=table).normalise([Finding("HP:0100001")])
    assert result.unresolved == ["HP:0100001"] and ("HP:0100001", "replaced_by_cycle") in codes(result)


def test_an_obsolete_id_without_a_replacement_is_an_error(mini_engine):
    table = ReplacedBy({}, without_replacement=["HP:0100003"])
    result = Normaliser(mini_engine, replaced_by=table).normalise([Finding("HP:0100003")])
    assert result.unresolved == ["HP:0100003"] and ("HP:0100003", "obsolete_no_replacement") in codes(result)


def test_an_id_the_index_knows_is_used_as_it_is_even_when_a_newer_table_replaces_it(mini_engine):
    table = ReplacedBy({SEIZURE: "HP:0100001"})
    assert Normaliser(mini_engine, replaced_by=table).normalise([Finding(SEIZURE)]).present == [SEIZURE]


def test_unparseable_and_unknown_ids_are_listed_once_and_cut(mini_normaliser):
    long_text = "x" * 500
    result = mini_normaliser.normalise([Finding("banana"), Finding("banana"), Finding("HP:9999999"), Finding(long_text), Finding("a\nb\x00c")])
    assert result.unresolved == ["banana", "HP:9999999", "x" * C.MAX_UNRESOLVED_CHARS, "a b c"]


# ---------------------------------------------------------------------------------------------------------------------------- aspects
def test_inheritance_onset_and_course_terms_pass_through_and_are_not_ranked(mini_normaliser):
    result = mini_normaliser.normalise([Finding(SEIZURE), Finding("HP:0000006"), Finding("HP:0003623"), Finding("HP:0001522"), Finding("HP:0003676")])
    assert result.present == [SEIZURE]
    assert result.passthrough.inheritance == ["HP:0000006"] and result.passthrough.onset == ["HP:0003623"]
    assert result.passthrough.modifier == ["HP:0001522", "HP:0003676"]  # clinical course is reported under modifier


def test_an_excluded_metadata_term_is_set_aside_with_a_flag(mini_normaliser):
    result = mini_normaliser.normalise([Finding("HP:0000006", excluded=True), Finding(SEIZURE)])
    assert result.passthrough.inheritance == [] and ("HP:0000006", "non_phenotypic_aspect") in codes(result)


def test_a_term_outside_the_phenotypic_subtree_is_flagged_not_ranked(real_normaliser):
    result = real_normaliser.normalise([Finding("HP:0040281"), Finding("HP:0001250")])
    assert result.present == ["HP:0001250"] and ("HP:0040281", "non_phenotypic_aspect") in codes(result) and result.unresolved == []


def test_the_worked_example_user_term_is_onset(real_normaliser):
    assert real_normaliser.normalise([Finding("HP:0003623")]).passthrough.onset == ["HP:0003623"]


def test_an_alternative_id_of_an_onset_term_maps_by_label(real_engine, real_normaliser):
    kb = real_engine.kb
    alt = next(i for i, name in kb.other_terms.items() if name == "Congenital onset" and i != "HP:0003577")
    result = real_normaliser.normalise([Finding(alt)])
    assert result.passthrough.onset == ["HP:0003577"] and ("HP:0003577", "obsolete_mapped") in codes(result)


# ------------------------------------------------------------------------------------------------------------------ contradiction and review
def test_one_id_present_and_excluded_abstains_and_names_the_term(mini_normaliser):
    result = mini_normaliser.normalise([Finding(SEIZURE), Finding(SEIZURE, excluded=True), Finding(MYOPIA)])
    assert result.abstain.code == "CONTRADICTORY_FINDINGS"
    assert result.abstain.message == ("The findings contradict each other: Seizure (HP:0001250) is recorded as both present and excluded. "
                                      "Resolve the conflict to continue.")
    assert result.present == [] and result.absent == [] and result.folded == []


def test_a_contradiction_through_an_alternative_id_is_found(mini_normaliser):
    result = mini_normaliser.normalise([Finding("HP:0000999"), Finding(SEIZURE, excluded=True)])
    assert result.abstain is not None


def test_a_term_held_for_review_is_flagged_and_not_ranked(mini_normaliser):
    result = mini_normaliser.normalise([Finding(SEIZURE), Finding(MYOPIA, excluded=True, review=("negation",))])
    assert result.present == [SEIZURE] and result.absent == [] and (MYOPIA, "low_confidence") in codes(result)


def test_an_accepted_term_is_ranked(mini_normaliser):
    result = mini_normaliser.normalise([Finding(SEIZURE), Finding(MYOPIA, excluded=True, review=("negation",))], accepted=["hp:545"])
    assert result.absent == [MYOPIA] and [c for c in codes(result) if c[1] != "over_general"] == []


def test_a_family_finding_is_flagged_family_history(mini_normaliser):
    result = mini_normaliser.normalise([Finding(MYOPIA, review=("family",))])
    assert result.present == [] and codes(result) == [(MYOPIA, "family_history")]


def test_a_held_negation_does_not_contradict_until_it_is_accepted(mini_normaliser):
    findings = [Finding(SEIZURE), Finding(SEIZURE, excluded=True, review=("negation",))]
    assert mini_normaliser.normalise(findings).abstain is None
    assert mini_normaliser.normalise(findings, accepted=[SEIZURE]).abstain is not None


# ------------------------------------------------------------------------------------------------------------------------ flags on the index
def test_common_terms_are_flagged_over_general_by_information_content(real_normaliser):
    result = real_normaliser.normalise([Finding("HP:0001250"), Finding("HP:0001166")])
    assert ("HP:0001250", "over_general") in codes(result) and ("HP:0001166", "over_general") not in codes(result)


def test_sibling_antonyms_are_flagged_and_both_kept(real_normaliser):
    result = real_normaliser.normalise([Finding("HP:0001252"), Finding("HP:0001276")])
    assert result.present == ["HP:0001252", "HP:0001276"] and result.abstain is None
    assert {("HP:0001252", "antonym_pair"), ("HP:0001276", "antonym_pair")} <= set(codes(result))


def test_unrelated_terms_are_not_antonyms(real_normaliser):
    assert not [c for c in codes(real_normaliser.normalise([Finding("HP:0001252"), Finding("HP:0000252")])) if c[1] == "antonym_pair"]


# ------------------------------------------------------------------------------------------------------------------------------- inputs
def test_findings_from_a_1a_result_carry_polarity_and_review_reasons(mini_proposer):
    findings = findings_from_s1a(mini_proposer.propose("Seizures. No myopia."))
    assert findings == [Finding(SEIZURE), Finding(MYOPIA, excluded=True, review=("negation",))]


def test_phenotype_terms_of_the_shared_schema_become_findings():
    terms = [PhenotypeTerm(hpo_id="HP:0001250", status="present"), PhenotypeTerm(hpo_id="HP:0000545", status="excluded")]
    assert findings_from_phenotype_terms(terms) == [Finding(SEIZURE), Finding(MYOPIA, excluded=True)]


def test_the_normaliser_accepts_any_form_of_id(mini_normaliser):
    assert sorted(mini_normaliser.normalise([Finding("hp:1250"), Finding("HP_0000545")]).present) == [MYOPIA, SEIZURE]
    assert normalize_hpo_id("hp:1250") == SEIZURE


def test_an_empty_input_gives_an_empty_profile_without_abstaining(mini_normaliser):
    result = mini_normaliser.normalise([])
    assert result.present == [] and result.absent == [] and result.abstain is None


def test_the_output_is_independent_of_the_input_order(mini_normaliser):
    findings = [Finding(FEBRILE), Finding(MYOPIA), Finding(ID, excluded=True), Finding("HP:0000006"), Finding("banana")]
    assert mini_normaliser.normalise(findings) == mini_normaliser.normalise(list(reversed(findings)))


def test_normalising_the_output_again_changes_nothing(mini_normaliser):
    first = mini_normaliser.normalise([Finding(FEBRILE), Finding(SEIZURE), Finding(MYOPIA, excluded=True), Finding(ID, excluded=True)])
    again = mini_normaliser.normalise([Finding(i) for i in first.present] + [Finding(i, excluded=True) for i in first.absent])
    assert (again.present, again.absent) == (first.present, first.absent)
