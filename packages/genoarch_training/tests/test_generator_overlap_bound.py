"""The 0.2 Jaccard bound that keeps a distractor's source disease away from the target disease (V17-IMP49-009, the survivor of the first mutant run).

The three shipped demo cases never reach this bound, so a flip of `>= 0.2` to `> 0.2` or `>= 0.18` left the whole suite green. Here the target disease has 40
terms and two invented diseases share terms with it: one exactly at the bound (12 shared, 60 in the union, 0.2) and one just under it (11 of 61, 0.18). The
first must never be the distractor source; the second may be. Everything is SYNTHETIC; the ids are plainly fake.
"""

from __future__ import annotations

from genoarch_training import jaccard, load_policy, sample_case
from genoarch_training.generator import DiseaseProfile, ProfileTerm

from ._helpers import ToySource, toy_terms

POLICY = load_policy()
SEEDS = range(40)


def fresh_terms(start: int, count: int) -> tuple[ProfileTerm, ...]:
    """Frequent invented terms that are not in the target disease, so that they can be drawn as a distractor."""
    return tuple(ProfileTerm(f"HP:99{start + i:05d}", f"SYNTHETIC term {start + i}", 0.9) for i in range(count))


class BoundSource(ToySource):
    """ToySource with A (the target) and B (shares nothing with A), plus two profiles that overlap A by a fixed number of terms."""

    def __init__(self) -> None:
        super().__init__()
        target = toy_terms(1, 40, 30)
        self._profiles = {
            "ORPHA:SYN-A": self._profiles["ORPHA:SYN-A"],
            "ORPHA:SYN-B": self._profiles["ORPHA:SYN-B"],
            "ORPHA:SYN-AT": DiseaseProfile("ORPHA:SYN-AT", "SYNTHETIC at the bound", target[:12] + fresh_terms(5001, 20)),  # 12 / (40 + 32 - 12) = 0.2
            "ORPHA:SYN-UNDER": DiseaseProfile("ORPHA:SYN-UNDER", "SYNTHETIC just under", target[:11] + fresh_terms(6001, 21)),  # 11 / (40 + 32 - 11) = 0.18
        }


def test_the_fixture_sits_exactly_at_and_just_under_the_bound():
    src = BoundSource()
    target = {t.id for t in src.profile("ORPHA:SYN-A").terms}
    assert jaccard(target, {t.id for t in src.profile("ORPHA:SYN-AT").terms}) == 0.2
    assert 0.18 < jaccard(target, {t.id for t in src.profile("ORPHA:SYN-UNDER").terms}) < 0.2
    assert jaccard(target, {t.id for t in src.profile("ORPHA:SYN-B").terms}) == 0.0


def test_a_disease_exactly_at_the_bound_is_never_the_distractor_source_and_one_just_under_it_can_be():
    src = BoundSource()
    sources = {sample_case(src, "ORPHA:SYN-A", seed, POLICY)["distractor_source"] for seed in SEEDS}
    assert "ORPHA:SYN-AT" not in sources
    assert {"ORPHA:SYN-B", "ORPHA:SYN-UNDER"} <= sources
