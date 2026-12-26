"""R15 pin (IMP104, tranche A) for the amount of text around the first difference that the equivalence check reports.

PIN15-intake-013 (CONTEXT_CHARS = 60).

The module text of `equivalence.py` says a difference is "returned as a Difference with the first place the two texts disagree" and gives no width for the
text shown around it, so the test pins the current width of 60 characters before the position: a change alters what a reader of a failed check sees,
which is an owner decision, not a bug fix. Found by a flip: widening it to 61 left the old suite green (the existing test checks that a difference is
returned, not how much text comes with it). The disagreement is made on purpose by a table that differs from the shipped rules; the cases are SYNTHETIC.
"""
import copy

from genoarch_intake import equivalence, synth
from genoarch_intake.engine import RuleEngine
from genoarch_intake.table import compile_table, default_table


def differences():
    raw = copy.deepcopy(dict(default_table().raw))
    next(r for r in raw["rules"] if r["id"] == "R05")["outcomes"][0]["when"] = "case.onset_hpo != null"  # an engine that disagrees on purpose
    report = equivalence.compare_cases(synth.random_cases(20261225, 40), source="random", engine=RuleEngine(compile_table(raw)))
    return report.differences


def test_a_difference_carries_sixty_characters_before_the_first_disagreement():
    """CONTEXT_CHARS = 60 (PIN15-intake-013): the text of a difference begins sixty characters before the first disagreement; no source gives the width."""
    found = differences()
    assert found and any(d.position > 60 for d in found)
    for d in found:
        assert equivalence._first_difference(d.reference, d.engine) == min(d.position, 60)
