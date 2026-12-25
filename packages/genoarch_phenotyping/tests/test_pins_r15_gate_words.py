"""R15 pin (IMP104, tranche A) for the words of the empty-set abstention of the specificity gate.

PIN15-phenotyping-043 (MSG_SET_EMPTY).

`constants.py` marks this sentence "AUTHOR WORDING: not in S01 or the SL11 catalogue" and lists it among the open constants (owner step: replace with
catalogue text), so the test pins the current wording: a change is an owner decision, not a bug fix. The calibration and the ranking are SYNTHETIC
(tests/phen_synthetic.py). Found by a flip: changing one letter of the sentence left the old suite green (the existing test checks the reason code
and the set size, not the words).
"""
from genoarch_phenotyping import Gate, RankedDisease, Ranking
from genoarch_phenotyping.models import Passthrough, S1aResult, S1bResult
from phen_synthetic import worked_example_calibration

MASS = 7_674_985


def test_an_empty_conformal_set_abstains_with_the_pinned_sentence_and_nothing_after_it():
    """With no next findings in the ranking the message is the sentence alone: no suggestion tail follows it."""
    s1b = S1bResult(
        present=["HP:0000252", "HP:0001250", "HP:0001263", "HP:0001290"], absent=[], passthrough=Passthrough(inheritance=[], onset=[], modifier=[]),
        folded=[], flags=[], unresolved=[], abstain=None,
    )
    ranking = Ranking(tuple(RankedDisease(f"SYNTH:D{i}", 0.001, ()) for i in range(1, 6)), n_universe=5)
    out = Gate(worked_example_calibration()).decide(s1b, s1a=S1aResult(terms=[]), ranking=ranking, alpha=0.1, ic_mass=MASS)
    assert out.verdict == "abstain" and out.reason_code == "SET_EMPTY"
    assert out.message == "No disease in the index reaches the confidence needed at your error budget."
