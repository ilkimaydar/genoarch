"""R15 pins (IMP104, tranche A) for the text layer: stop words, spelling rules, irregular plurals and the abbreviations that keep a sentence open.

PIN15-phenotyping-051 (STOPWORDS), -052 (SPELLING_RULES), -053 (IRREGULAR), -054 (ABBREVIATION_DOTS).

All four tables are the package's own lexical choices (module text of `genoarch_phenotyping.text`: "every rule is a plain character rule", written for
this package). S01 section 4 asks for light stemming and gives no list, so no source states an entry: each test pins the current value, and a change is a
spec or owner decision, not a bug fix. Inputs are plain English words, no case text. Found by a flip: dropping one member of each table left the old
suite green.
"""
import pytest
from genoarch_phenotyping.lexicon import Lexicon
from genoarch_phenotyping.text import ABBREVIATION_DOTS, IRREGULAR, SPELLING_RULES, STOPWORDS, spell, split_sentences, stem

STOP_LIST = "a an and are as at be by for from in is of on or the to was were with without".split()
SPELLING_EXAMPLES = [
    ("haemoglobin", "hemoglobin"), ("anaemia", "anemia"), ("oedema", "edema"), ("oesophagus", "esophagus"), ("foetal", "fetal"),
    ("paediatric", "pediatric"), ("gynaecomastia", "gynecomastia"), ("diarrhoea", "diarrhea"), ("anaesthesia", "anesthesia"), ("caecum", "cecum"),
    ("oestrogen", "estrogen"), ("coeliac", "celiac"), ("tumour", "tumor"), ("colour", "color"), ("centre", "center"),
]
ABBREVIATIONS = "dr mr mrs ms vs approx fig st yr yrs mo mos wk wks hx dx tx pt cf e.g i.e".split()


def test_the_stop_word_list_is_the_current_one():
    """Pins the 21 stop words; the list decides which phrases count as content (span length feature) and which dictionary phrases are refused."""
    assert STOPWORDS == frozenset(STOP_LIST) and len(STOP_LIST) == 21


@pytest.mark.parametrize("word", STOP_LIST)
def test_a_dictionary_phrase_made_only_of_one_stop_word_is_skipped(word):
    """A synonym that is nothing but a stop word is refused by the lexicon (counted as skipped), whichever stop word it is."""
    lexicon = Lexicon(["HP:0000001"], ["Findings of note"], [[word]], [1_000_000])
    assert lexicon.n_skipped == 1 and lexicon.n_phrases == 1


def test_a_phrase_with_a_content_word_is_not_skipped():
    """Control for the stop-word test (PIN15-phenotyping-051): a phrase with a content word is kept; STOPWORDS is the package's own list, S01 gives none."""
    lexicon = Lexicon(["HP:0000001"], ["Findings of note"], [["without note"]], [1_000_000])
    assert lexicon.n_skipped == 0 and lexicon.n_phrases == 2


def test_the_spelling_table_has_fifteen_rules():
    """The table is ordered substring rewrites; fifteen entries at this commit, each with an example below."""
    assert len(SPELLING_RULES) == len(SPELLING_EXAMPLES) == 15


@pytest.mark.parametrize("british,american", SPELLING_EXAMPLES)
def test_each_spelling_rule_maps_its_british_form_to_the_american_one(british, american):
    """One example per rule: removing or changing a rule leaves its example unconverted."""
    assert spell(british) == american
    assert spell(british.upper()) == american


@pytest.mark.parametrize("plural,singular", [("feet", "foot"), ("teeth", "tooth"), ("children", "child")])
def test_the_three_irregular_plurals_stem_to_their_singular(plural, singular):
    """IRREGULAR (PIN15-phenotyping-053): feet, teeth and children stem to foot, tooth and child; S01 section 4 asks for light stemming but lists no entry."""
    assert stem(plural) == singular


def test_the_irregular_table_is_the_current_one():
    """Value pin of IRREGULAR (three entries, PIN15-phenotyping-053); no source states an entry, so a change is a spec or owner decision."""
    assert IRREGULAR == {"feet": "foot", "teeth": "tooth", "children": "child"}


def test_the_abbreviation_list_is_the_current_one():
    """Value pin of ABBREVIATION_DOTS (PIN15-phenotyping-054): the 21 abbreviations that keep a sentence open at a full stop; no source states the list."""
    assert ABBREVIATION_DOTS == frozenset(ABBREVIATIONS) and len(ABBREVIATIONS) == 21


@pytest.mark.parametrize("abbreviation", ABBREVIATIONS)
def test_a_full_stop_after_a_listed_abbreviation_does_not_end_the_sentence(abbreviation):
    """ABBREVIATION_DOTS (PIN15-phenotyping-054): a full stop after any of the 21 listed abbreviations keeps the sentence open; no source states the list."""
    text = f"{abbreviation.capitalize()}. noted at birth"
    assert split_sentences(text) == [(0, len(text))]


def test_a_full_stop_after_an_unlisted_word_ends_the_sentence():
    """The control for the test above: the same shape with a word outside the list gives two sentences."""
    assert len(split_sentences("Seizure. noted at birth")) == 2
