"""R17 pin (FIX09D, VER29D-001) for the set of comparison operators of the rule expression language.

PIN15-intake-014 (COMPARISONS, `expr.py` line 41).

The grammar in the module text of `expr.py` lists eight comparison forms: six symbols and the words `in` and `not in`; the set holds the same eight. The
old suite reaches the six symbols (dropping `>=` or `<` breaks the loading of the default rule table at collection of test_corpus.py), but not the two
words: the tokeniser reads a word as a name or a keyword, never as an operator token, and the parser takes `in` and `not in` on a branch of its own, so no
input can look them up in the set and removing them changes no tree (the builder called them possibly dead). Removing them is a source choice for the
owner and is not made here. This file pins the value of the set directly (no seam reaches the two words) and keeps the evidence for the dead pair as a test.
The expressions are SYNTHETIC.
"""
import pytest
from genoarch_intake import expr
from genoarch_intake.expr import Binary, Name, parse

SYMBOLS = ("==", "!=", "<", "<=", ">", ">=")
KEYWORD_TEXTS = ["a in b", "a not in b", "x in [1, 2]", "not x in [1]", "(a not in b) and (c in d)"]


def test_the_set_of_comparison_operators_is_the_current_eight():
    """The grammar of the module text names these eight forms; no seam reaches `in` and `not in`, so the value is asserted directly."""
    assert expr.COMPARISONS == frozenset({"==", "!=", "<", "<=", ">", ">=", "in", "not in"})


@pytest.mark.parametrize("op", SYMBOLS)
def test_each_symbol_member_is_read_as_a_comparison(op):
    """The six symbols are operator tokens that the parser looks up in the set; the module text states them in the grammar."""
    assert parse(f"a {op} b") == Binary(op, Name("a"), Name("b"))


def test_a_keyword_operator_never_reaches_the_set_so_the_two_word_members_change_nothing(monkeypatch):
    """`in` and `not in` are keyword tokens parsed on their own branch: a set without the two words yields the same trees (possibly dead members)."""
    tokens = [token for text in KEYWORD_TEXTS for token in expr._tokenise(text)]
    assert {value for kind, value in tokens if kind == "kw"} >= {"in", "not"}
    assert not any(value.isalpha() for kind, value in tokens if kind == "op")
    with_words = [expr._Parser(text).parse() for text in KEYWORD_TEXTS]
    assert with_words[0] == Binary("in", Name("a"), Name("b")) and with_words[1] == Binary("not in", Name("a"), Name("b"))
    monkeypatch.setattr(expr, "COMPARISONS", expr.COMPARISONS - {"in", "not in"})
    assert [expr._Parser(text).parse() for text in KEYWORD_TEXTS] == with_words
