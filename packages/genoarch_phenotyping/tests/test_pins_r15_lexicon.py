"""R15 pin (IMP104, tranche A) for the longest single capital word that the lexicon treats as an abbreviation.

PIN15-phenotyping-030 (MAX_ABBREVIATION_LETTERS = 6).

No source states the value: `lexicon.py` has no comment on the 6-letter limit. The tests pin the current value at its boundary, so a change is an owner
or spec decision, not a bug fix. Found by a flip: raising the limit to 7 left the old suite green.
"""
from genoarch_phenotyping.lexicon import Lexicon


def test_a_six_letter_capital_word_is_an_abbreviation_and_a_seven_letter_one_is_not():
    """The abbreviation route takes a single all-capital word of at most six letters; a longer one goes to the ordinary stemmed index."""
    lexicon = Lexicon(
        ["HP:0000001", "HP:0000002"], ["First finding", "Second finding"], [["ABCDEF"], ["ABCDEFG"]], [1_000_000, 1_000_000],
    )
    assert "ABCDEF" in lexicon.abbreviations and ("abcdef",) not in lexicon.index
    assert "ABCDEFG" not in lexicon.abbreviations and ("abcdefg",) in lexicon.index


def test_a_two_letter_capital_word_is_an_abbreviation():
    """The low end of the range: two letters is the shortest a capital word can be (`is_upper_word` needs two letters)."""
    lexicon = Lexicon(["HP:0000001"], ["First finding"], [["AB"]], [1_000_000])
    assert "AB" in lexicon.abbreviations
