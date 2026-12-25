"""R15 pins (IMP103) for the name-run limits, the connector and role-word lists, the apostrophe set and the eponym head rule of genoarch_privacy.

Every text here is SYNTHETIC, not a real person (made-up names, no real record). The README does not state these values and the specification text
was not read for this wave, so each test pins the current value: a change is an owner or specification decision, not a bug (PLAN15 tranche A, rule 6d).
"""
import pytest
from genoarch_privacy.labels import build_label_table
from genoarch_privacy.textutil import tokens

from ._helpers import detections

SOURCE = {"kind": "synthetic", "note": "SYNTHETIC, not a real person"}


def _hits(ctx, text: str, rule: str) -> list:
    return [d[0] for d in detections(ctx, text) if d[3] == rule]


def test_a_name_after_a_title_runs_at_most_three_tokens(syn_ctx):
    """MAX_CONTEXT_TOKENS = 3 (PIN15-privacy-022): after a title the name run is cut at three capitalised tokens."""
    assert _hits(syn_ctx, "Dr. Alpha Bravo Charlie Delta said", "N-TITLE") == ["Alpha Bravo Charlie"]


def test_a_name_after_a_label_runs_at_most_four_tokens(syn_ctx):
    """MAX_CONTEXT_TOKENS = 3 (PIN15-privacy-022): after a label such as `Name:` the run limit is one more, four tokens."""
    assert _hits(syn_ctx, "Name: Alpha Bravo Charlie Delta Echo", "N-LABEL") == ["Alpha Bravo Charlie Delta"]


def test_a_name_after_a_role_word_runs_at_most_three_tokens(syn_ctx):
    """MAX_CONTEXT_TOKENS = 3 (PIN15-privacy-022): after a role word such as `patient` the name run is cut at three tokens."""
    assert _hits(syn_ctx, "the patient Alpha Bravo Charlie Delta", "N-WEAK") == ["Alpha Bravo Charlie"]


CONNECTORS = ("de", "del", "della", "di", "da", "van", "von", "der", "den", "la", "le", "du", "des", "el", "al", "bin", "ibn", "dos", "ter", "ten")


@pytest.mark.parametrize("connector", CONNECTORS)
def test_each_connector_joins_two_capitalised_name_tokens(syn_ctx, connector):
    """names.CONNECTORS (PIN15-privacy-061): a lower-case connector between two capitalised tokens keeps them in one name run (twenty words)."""
    assert _hits(syn_ctx, f"Dr. Anna {connector} Berg said", "N-TITLE") == [f"Anna {connector} Berg"]


@pytest.mark.parametrize("word", ["patient", "pt", "client", "child", "infant", "baby", "boy", "girl", "man", "woman", "proband", "individual"])
def test_each_weak_context_word_makes_the_next_capitalised_word_a_name(syn_ctx, word):
    """WEAK_CONTEXT_WORDS (PIN15-privacy-062): a capitalised unknown word right after one of these twelve words is taken as a name (rule N-WEAK)."""
    assert _hits(syn_ctx, f"the {word} Zorg arrived", "N-WEAK") == ["Zorg"]


def test_a_curly_and_a_straight_apostrophe_both_stay_inside_a_token():
    """APOS (PIN15-privacy-071): an internal apostrophe, straight or curly, does not split a token (O'Neil is one word)."""
    assert [t.surface for t in tokens("O\u2019Neil and O'Neil")] == ["O\u2019Neil", "and", "O'Neil"]


def test_an_eponym_head_needs_four_letters():
    """MIN_HEAD_LETTERS = 4 (PIN15-privacy-020): a one-word eponym head of four letters enters the table, one of three letters does not."""
    table = build_label_table(["Lenz syndrome", "Lee syndrome"], [], SOURCE)
    assert ("lenz",) in table.heads
    assert ("lee",) not in table.heads


def test_dos_joins_the_parts_of_one_eponym_head():
    """labels.CONNECTORS (PIN15-privacy-055): the connector `dos` between two capitalised words keeps them as one head of the label table."""
    table = build_label_table(["Santos dos Reis syndrome"], [], SOURCE)
    assert ("santos", "dos", "reis") in table.heads
