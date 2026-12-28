"""R17 pin (FIX09D, VER29D-008) for the cap on the next findings that the specificity gate suggests.

PIN15-phenotyping-029 (NEXT_EVIDENCE_MAX = 3).

The comment on the constant (`constants.py` line 56) cites S01 section 5: the 1d message names three next findings. The old suite caught the value
lowered to 2 (the worked example names three) but not raised to 4, because no old ranking holds more than three next findings, so the cap was never
reached. These tests give the gate four or more and show that exactly three come out, both in the `next_evidence` list and in the sentence the cap
feeds (the message of an abstention). S01 section 5 names three next findings in the message only; the package applies the same cap to the list, which
the specification does not state. A change of the cap is a spec or owner decision, not a bug fix. The calibration and the rankings are SYNTHETIC
(tests/phen_synthetic.py).
"""
import pytest
from genoarch_phenotyping import Gate, NextPhenotype, Ranking
from genoarch_phenotyping.models import Passthrough, S1aResult, S1bResult
from phen_synthetic import variant_b_ranking, worked_example_calibration, worked_example_ranking

MASS = 7_674_985
FIRST_THREE = ["HP:0001250", "HP:0000252", "HP:0001252"]  # Seizure, Microcephaly, Hypotonia: the three next findings of variant B, in gain order
SENTENCE_OF_THREE = (
    "These phenotypes do not separate the candidate diseases at your error budget (37 diseases remain plausible). "
    "Examining Seizure, Microcephaly or Hypotonia would narrow them most."
)


def with_next(ranking, count):
    """The ranking with exactly `count` next findings in falling order of gain: its own first, then synthetic ones (ids are not real HPO ids)."""
    own = list(ranking.next_phenotypes)
    extra = [NextPhenotype(f"HP:000{9001 + i}", f"Synthetic finding {i + 1}", round(0.2 - 0.01 * i, 2)) for i in range(max(0, count - len(own)))]
    return Ranking(ranking.diseases, ranking.n_universe, tuple((own + extra)[:count]), ranking.open_world_abstain)


def s1b(present):
    return S1bResult(
        present=list(present), absent=[], passthrough=Passthrough(inheritance=[], onset=[], modifier=[]), folded=[], flags=[], unresolved=[], abstain=None,
    )


@pytest.mark.parametrize("count", [4, 5, 8])
def test_four_or_more_next_findings_give_exactly_three_suggestions_and_a_message_that_names_three(count):
    """The cap is 3 (S01 section 5 names three next findings in the 1d message); the fourth and later findings are neither listed nor named."""
    ranking = with_next(variant_b_ranking(), count)
    assert len(ranking.next_phenotypes) == count
    out = Gate(worked_example_calibration(), k_max=10).decide(s1b(["HP:0001263"]), s1a=None, ranking=ranking, alpha=0.1, ic_mass=1_510_000)
    assert out.verdict == "abstain" and out.reason_code == "SET_TOO_LARGE"
    assert [n.id for n in out.next_evidence] == FIRST_THREE
    assert out.message == SENTENCE_OF_THREE and "Synthetic finding" not in out.message


def test_exactly_three_next_findings_are_all_suggested():
    """The control: the cap does not cut a ranking that holds only three (the worked example of variant B)."""
    out = Gate(worked_example_calibration(), k_max=10).decide(
        s1b(["HP:0001263"]), s1a=None, ranking=with_next(variant_b_ranking(), 3), alpha=0.1, ic_mass=1_510_000,
    )
    assert [n.id for n in out.next_evidence] == FIRST_THREE and out.message == SENTENCE_OF_THREE


def test_a_proceed_and_the_calibrated_score_rule_cap_the_list_at_three_too():
    """Every verdict builds its list with the same cap: rule A proceed, rule B proceed and abstain, and the not-calibrated abstention."""
    proceed = Gate(worked_example_calibration(), k_max=10).decide(
        s1b(["HP:0001263", "HP:0001250", "HP:0000252", "HP:0001290"]), s1a=S1aResult(terms=[]), ranking=with_next(worked_example_ranking(), 5), alpha=0.1,
        ic_mass=MASS,
    )
    assert proceed.verdict == "proceed" and [n.id for n in proceed.next_evidence] == ["HP:0001999", "HP:0011097", "HP:0009001"]
    ranking = with_next(variant_b_ranking(), 5)
    rule_b_proceed = Gate(tau=0.5, rule="B").decide(s1b(["HP:0001263"]), s1a=None, ranking=ranking, alpha=0.1, score=0.9)
    assert rule_b_proceed.verdict == "proceed" and [n.id for n in rule_b_proceed.next_evidence] == FIRST_THREE
    rule_b_abstain = Gate(tau=0.5, rule="B").decide(s1b(["HP:0001263"]), s1a=None, ranking=ranking, alpha=0.1, score=0.1)
    assert rule_b_abstain.verdict == "abstain" and [n.id for n in rule_b_abstain.next_evidence] == FIRST_THREE
    assert rule_b_abstain.message.endswith("Examining Seizure, Microcephaly or Hypotonia would narrow them most.")
    uncalibrated = Gate().decide(s1b(["HP:0001263"]), s1a=None, ranking=ranking, alpha=0.1)
    assert uncalibrated.reason_code == "GATE_NOT_CALIBRATED" and [n.id for n in uncalibrated.next_evidence] == FIRST_THREE


def test_the_docstring_keeps_what_s01_section_5_gives_about_the_cap():
    """VER33B-006: keeps the sentence that VER31D-003 replaced from coming back (S01 section 5 names three next findings in the message only)."""
    doc = " ".join(__doc__.split())
    for old in ("is UNVERIFIED " "here", "no spec file " "was read"):
        assert old not in doc, old
    assert "S01 section 5 names three next findings in the message only" in doc and "the specification does not state" in doc
