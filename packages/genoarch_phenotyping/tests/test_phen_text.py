"""Unit tests of the tokeniser, spelling rules, stemmer and sentence splitter (`genoarch_phenotyping.text`)."""
import pytest
from genoarch_phenotyping.text import is_upper_word, spell, split_sentences, stem, tokenize


def test_token_offsets_are_code_points_into_the_original_text():
    text = "Caf\u00e9 \U0001f600 hypotonia, seizures"
    tokens = tokenize(text)
    assert [text[t.start:t.end] for t in tokens] == ["Caf\u00e9", "hypotonia", "seizures"]
    assert tokens[1].start == 7  # the emoji is one code point, not two UTF-16 units


@pytest.mark.parametrize("raw,expected", [
    ("Anaemia", "anemia"), ("oedema", "edema"), ("Haemorrhage", "hemorrhage"), ("diarrhoea", "diarrhea"), ("tumour", "tumor"),
    ("organised", "organized"), ("hospitalisation", "hospitalization"), ("Child's", "childs"), ("seizure", "seizure"),
])
def test_spelling_rules(raw, expected):
    assert spell(raw) == expected


def test_spelling_rules_do_not_touch_short_words():
    assert spell("rised") == "rised" and spell("sation") == "sation"


@pytest.mark.parametrize("word,expected", [
    ("seizures", "seizure"), ("anomalies", "anomaly"), ("glasses", "glass"), ("boxes", "box"), ("status", "status"), ("diagnosis", "diagnosis"),
    ("feet", "foot"), ("ears", "ear"), ("ass", "ass"), ("2023", "2023"), ("childrens", "child"), ("rashes", "rash"), ("diabetes", "diabete"),
])
def test_light_stemmer(word, expected):
    assert stem(word) == expected


def test_stemmer_is_idempotent_on_its_common_outputs():
    for word in ("seizure", "anomaly", "glass", "box", "status", "foot", "ear"):
        assert stem(stem(word)) == stem(word)


@pytest.mark.parametrize("raw,expected", [("GDD", True), ("ASD", True), ("Gdd", False), ("gdd", False), ("A1", False), ("A", False), ("HP1", True)])
def test_upper_word_detection(raw, expected):
    assert is_upper_word(raw) is expected


def test_tokens_mark_abbreviation_candidates():
    tokens = tokenize("GDD and Seizure")
    assert [t.upper for t in tokens] == [True, False, False]


def test_sentences_split_after_full_stop_newline_and_semicolon():
    text = "No fever. Seizures began; later worse\nNext line"
    assert [text[a:b] for a, b in split_sentences(text)] == ["No fever.", " Seizures began;", " later worse\n", "Next line"]


def test_full_stop_after_an_abbreviation_or_inside_a_number_does_not_split():
    assert len(split_sentences("Patient vs. sibling had weight 4.5 kg.")) == 1


def test_question_mark_splits_only_before_whitespace():
    assert len(split_sentences("Seizure? Yes.")) == 2
    assert len(split_sentences("seizure?yes")) == 1


def test_blank_stretches_are_dropped():
    assert split_sentences("  \n \n") == []
    assert split_sentences("") == []
