"""1a tests: dictionary matching, grouping, confidence, abstention, determinism (mini fixture and the shipped index)."""
import json

import pytest
from genoarch_phenotyping import LexicalProposer, S1aTerm
from genoarch_phenotyping import constants as C
from genoarch_phenotyping.confidence import match_kind, mention_conf_milli, review_reasons
from genoarch_phenotyping.lexicon import Lexicon
from pydantic import ValidationError

WORKED_TEXT = (
    "Male infant with generalized hypotonia and global developmental delay from birth, a seizure at 4 months, and microcephaly. "
    "No hearing impairment."
)
WORKED_SPANS = {
    "HP:0001290": [[17, 38]], "HP:0001263": [[43, 69]], "HP:0001250": [[84, 91]], "HP:0000252": [[109, 121]], "HP:0000365": [[126, 144]],
}


def by_id(result):
    return {t.id: t for t in result.terms}


# ---------------------------------------------------------------------------------------------------------------- the worked example
def test_worked_example_text_gives_the_five_terms_and_spans_of_the_spec(real_proposer):
    result = real_proposer.propose(WORKED_TEXT, n_user_terms=1)
    found = by_id(result)
    assert {k: [list(s) for s in v.spans] for k, v in found.items()} == WORKED_SPANS
    assert [found[i].assertion for i in WORKED_SPANS] == ["present"] * 4 + ["excluded"]
    assert result.abstain is None


def test_worked_example_spans_cut_the_surface_forms_out_of_the_text(real_proposer):
    found = by_id(real_proposer.propose(WORKED_TEXT))
    assert [WORKED_TEXT[a:b] for a, b in (s for t in found.values() for s in t.spans)] == [
        "generalized hypotonia", "global developmental delay", "seizure", "microcephaly", "hearing impairment"]


def test_worked_example_negated_term_is_held_for_review_and_the_others_are_not(real_proposer):
    found = by_id(real_proposer.propose(WORKED_TEXT))
    assert found["HP:0000365"].needs_review and found["HP:0000365"].review_reasons == ["negation"]
    assert not any(found[i].needs_review for i in ("HP:0001290", "HP:0001263", "HP:0001250", "HP:0000252"))


def test_extractor_is_named_lexical_and_confidence_is_below_one(real_proposer):
    for term in real_proposer.propose(WORKED_TEXT).terms:
        assert term.extractors == ["lexical"] and 0.1 <= term.conf <= 0.99


# ---------------------------------------------------------------------------------------------------------------------- matching rules
def test_the_longest_match_wins_over_its_parts(mini_proposer):
    result = mini_proposer.propose("Recurrent febrile seizure noted.")
    assert [t.id for t in result.terms] == ["HP:0002373"] and result.terms[0].spans == [(10, 25)]


def test_matching_ignores_case_plural_and_hyphen_case(mini_proposer):
    assert [t.id for t in mini_proposer.propose("MYOPIA, and Focal Seizures.").terms] == ["HP:0000545", "HP:0007359"]


def test_a_synonym_maps_to_its_term(mini_proposer):
    term = mini_proposer.propose("Known nearsightedness in the family").terms[0]
    assert term.id == "HP:0000545" and term.label == "Myopia"


def test_repeated_mentions_make_one_term_with_two_spans(mini_proposer):
    result = mini_proposer.propose("Seizures began at age 2. Later the seizures recurred.")
    assert len(result.terms) == 1 and len(result.terms[0].spans) == 2


def test_a_negated_and_a_present_mention_of_one_term_stay_two_terms(mini_proposer):
    result = mini_proposer.propose("Seizures began at age 2. No seizures since.")
    assert sorted(t.assertion for t in result.terms) == ["excluded", "present"]


def test_terms_are_ordered_by_first_span(mini_proposer):
    result = mini_proposer.propose("Arachnodactyly, then myopia, then seizures.")
    assert [t.spans[0][0] for t in result.terms] == sorted(t.spans[0][0] for t in result.terms)


def test_abbreviations_match_only_in_capitals(real_proposer):
    assert [t.id for t in real_proposer.propose("GDD noted.").terms] == ["HP:0001263"]
    assert real_proposer.propose("the gdd noted.").terms == []


def test_an_ambiguous_abbreviation_is_held_for_review(real_proposer):
    term = real_proposer.propose("ASD present.").terms[0]
    assert term.needs_review and "ambiguous" in term.review_reasons


def test_text_without_dictionary_words_has_no_terms(mini_proposer):
    assert mini_proposer.propose("The weather was fine and the clinic was busy.").terms == []


def test_offsets_count_code_points(mini_proposer):
    text = "\U0001f600 seizure"
    term = mini_proposer.propose(text).terms[0]
    assert term.spans == [(2, 9)] and text[2:9] == "seizure"


def test_british_spelling_is_matched_through_the_spelling_rules(real_proposer):
    ids = {t.id for t in real_proposer.propose("Anaemia and oedema.").terms}
    assert ids == {"HP:0001903", "HP:0000969"}


# ---------------------------------------------------------------------------------------------------------------------------- abstention
def test_too_little_text_abstains_with_the_exact_message(mini_proposer):
    result = mini_proposer.propose("The patient was seen in clinic.")
    assert result.abstain.code == "TOO_LITTLE_TEXT" and result.abstain.message == (
        "Not enough clinical text to extract phenotypes. Add findings or enter HPO terms directly.")


def test_empty_text_abstains(mini_proposer):
    assert mini_proposer.propose("").abstain.code == "TOO_LITTLE_TEXT"


def test_one_confident_term_is_not_enough_but_two_are(mini_proposer):
    assert mini_proposer.propose("Seizures.").abstain is not None
    assert mini_proposer.propose("Seizures and myopia.").abstain is None


def test_typed_terms_count_toward_the_minimum(mini_proposer):
    assert mini_proposer.propose("Seizures.", n_user_terms=1).abstain is None


def test_held_terms_do_not_count_toward_the_minimum(mini_proposer):
    assert mini_proposer.propose("Possible seizures and possible myopia.").abstain is not None


def test_text_over_the_limit_is_refused(mini_proposer):
    with pytest.raises(ValueError, match="longer than"):
        mini_proposer.propose("a" * (C.MAX_TEXT_CHARS + 1))


def test_text_must_be_a_string(mini_proposer):
    with pytest.raises(TypeError):
        mini_proposer.propose(None)


# ------------------------------------------------------------------------------------------------------------------- confidence arithmetic
def test_confidence_arithmetic_follows_the_documented_table():
    base = {"kind": "label_exact", "n_content": 2, "ic6": 2_000_000, "n_candidates": 1, "reasons": []}
    assert mention_conf_milli(**base) == 910
    assert mention_conf_milli(**{**base, "reasons": ["negation"]}) == 870
    assert mention_conf_milli(**{**base, "reasons": ["uncertain"]}) == 710
    assert mention_conf_milli(**{**base, "n_candidates": 3}) == 750
    assert mention_conf_milli(**{**base, "ic6": 3_500_000, "n_content": 3}) == 960
    assert mention_conf_milli(**{**base, "kind": "abbreviation", "n_content": 1}) == 640 - 60 + 10


def test_confidence_is_clamped_to_the_floor_and_the_cap(monkeypatch):
    monkeypatch.setitem(C.CONF_BASE_MILLI, "label_exact", 1100)
    assert mention_conf_milli(kind="label_exact", n_content=3, ic6=9_000_000, n_candidates=1, reasons=[]) == C.CONF_CAP_MILLI
    monkeypatch.setitem(C.CONF_ASSERTION_MILLI, "uncertain", -900)
    assert mention_conf_milli(kind="abbreviation", n_content=1, ic6=0, n_candidates=9, reasons=["uncertain"]) == C.CONF_FLOOR_MILLI


def test_with_the_shipped_table_the_best_confidence_is_below_the_cap():
    best = mention_conf_milli(kind="label_exact", n_content=3, ic6=9_000_000, n_candidates=1, reasons=[])
    assert best == 960 < C.CONF_CAP_MILLI


def test_match_kind_names_the_four_dictionary_kinds_and_abbreviations():
    assert match_kind(label=True, exact=True, abbreviation=False) == "label_exact"
    assert match_kind(label=False, exact=False, abbreviation=False) == "synonym_stem"
    assert match_kind(label=True, exact=True, abbreviation=True) == "abbreviation"


def test_review_reasons_keep_the_documented_order():
    assert review_reasons(["family", "negation", "uncertain"], 800, 2) == ("negation", "uncertain", "family", "ambiguous")
    assert review_reasons([], 400, 1) == ("low_confidence",)
    assert review_reasons([], 900, 1) == ()


# -------------------------------------------------------------------------------------------------------------------------- output model
def test_review_flag_and_reasons_must_agree():
    base = {"id": "HP:0001250", "label": "Seizure", "assertion": "present", "conf": 0.9, "spans": [(0, 7)], "extractors": ["lexical"]}
    with pytest.raises(ValidationError):
        S1aTerm(**base, needs_review=True, review_reasons=[])
    with pytest.raises(ValidationError):
        S1aTerm(**base, needs_review=False, review_reasons=["negation"])


def test_the_model_rejects_a_bad_span_and_an_unknown_field():
    base = {"id": "HP:0001250", "label": "Seizure", "assertion": "present", "conf": 0.9, "extractors": ["lexical"], "needs_review": False}
    with pytest.raises(ValidationError):
        S1aTerm(**base, spans=[(5, 5)])
    with pytest.raises(ValidationError):
        S1aTerm(**base, spans=[(0, 7)], extra_field=1)


# ------------------------------------------------------------------------------------------------------------------------------ the lexicon
def test_the_real_lexicon_has_the_shipped_terms_and_synonyms(real_engine):
    stats = Lexicon.from_kb(real_engine.kb).stats()
    assert stats["terms"] == len(real_engine.kb.term_ids) and stats["keys"] > 40_000 and stats["max_phrase_words"] <= C.MAX_PHRASE_TOKENS


def test_the_lexicon_fingerprint_follows_its_source(mini_engine):
    kb = mini_engine.kb
    one = Lexicon.from_kb(kb).fingerprint()
    assert one == Lexicon.from_kb(kb).fingerprint()
    other = Lexicon(kb.term_ids, ["X" + n for n in kb.names], kb.synonyms, [0] * len(kb.term_ids)).fingerprint()
    assert other != one


def test_overlong_phrases_are_skipped():
    lex = Lexicon(["HP:0000001"], ["w " * (C.MAX_PHRASE_TOKENS + 1)], [[]], [0])
    assert lex.stats()["skipped_phrases"] == 1 and lex.stats()["keys"] == 0


def test_the_revision_label_names_package_rules_and_dictionary(mini_proposer):
    label = mini_proposer.revision()
    assert label.startswith("genoarch_phenotyping 0.1.0; rules ") and "lexicon " in label


# ------------------------------------------------------------------------------------------------------------------------------ determinism
def test_the_same_input_twice_gives_byte_identical_json(real_proposer):
    one = json.dumps(real_proposer.propose(WORKED_TEXT).to_dict(), sort_keys=True)
    two = json.dumps(LexicalProposer(real_proposer.lexicon).propose(WORKED_TEXT).to_dict(), sort_keys=True)
    assert one == two


def test_mentions_do_not_depend_on_what_was_proposed_before(mini_proposer):
    first = mini_proposer.propose("Seizures and myopia.").to_dict()
    mini_proposer.propose("Arachnodactyly, no seizures.")
    assert mini_proposer.propose("Seizures and myopia.").to_dict() == first
