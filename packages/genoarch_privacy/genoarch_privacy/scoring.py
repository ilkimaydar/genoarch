"""The re-identification score (SF3 section 4.4) and the generalisation ladder (section 5).

A *view* is what would leave: the present HPO terms, optional gene symbols and optional sex. A corpus record is *consistent* with a view when every
released term is the record's term or an ancestor of one (the view terms lie inside the record's ancestor-closed set), every released gene is one of the
record's genes, and the sex matches when the view states one (a record with no recorded sex does not match a stated sex: fail closed). `k_hat` is the
number of consistent records; `score` is 1/k_hat; no consistent record means the profile is uncovered and is treated as unique. A *public match* is a
consistent record whose own terms are all covered by the view's terms and which shares a released gene: the view could name that published case.

Ladder levels evaluated here: g0 as entered; g1 without genes; g3 with every term replaced by its organ-system classes. g2 (cap information content) and g4
(counts only) and the simulation that calibrates the ladder against an adversary are task F3-09 and are not built. This is my own design (SF3 says so):
no published method scores HPO-profile uniqueness this way (UNVERIFIED), and the corpus is small and made of published cases, so a score is not a real-world
probability of re-identification.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .constants import LADDER_EVALUATED, MAX_LADDER_LEVEL, MIN_K_FOR_TAU
from .corpus import CorpusIndex, CorpusRecord
from .fields import FieldView

LEVELS = ("g0", "g1", "g3")


@dataclass(frozen=True)
class LevelScore:
    level: str
    terms: tuple[str, ...]
    genes: tuple[str, ...]
    k_hat: int


@dataclass(frozen=True)
class Scoring:
    """Scores at each evaluated level, the first record id of a public match (or None) and the first level that clears the limit (or None)."""

    levels: tuple[LevelScore, ...]
    public_match_id: Optional[str]
    passing_level: Optional[str]
    need: int

    def at(self, level: str) -> LevelScore:
        return next(item for item in self.levels if item.level == level)

    @property
    def highest(self) -> LevelScore:
        return self.levels[-1]


def need_for(tau: float) -> int:
    """The smallest k_hat that clears tau: ceil(1/tau), from the written-out table."""
    return MIN_K_FOR_TAU[tau]


def is_consistent(record: CorpusRecord, terms: tuple[str, ...], genes: tuple[str, ...], sex: Optional[str]) -> bool:
    return all(t in record.closed for t in terms) and all(g in record.genes for g in genes) and (sex is None or record.sex == sex)


def count_consistent(corpus: CorpusIndex, terms: tuple[str, ...], genes: tuple[str, ...], sex: Optional[str]) -> int:
    return sum(1 for record in corpus.records if is_consistent(record, terms, genes, sex))


def _organ_terms(corpus: CorpusIndex, terms: tuple[str, ...]) -> tuple[str, ...]:
    """Ladder g3: each term becomes its organ-system classes; a term the ontology does not know stays as it is (it will match nothing: fail closed)."""
    out: set[str] = set()
    for term in terms:
        organs = corpus.ontology.organ_systems_of(term)
        out.update(organs if organs else (term,))
    return tuple(sorted(out))


def public_match(corpus: CorpusIndex, view: FieldView) -> Optional[str]:
    """Id of the first published record that the g0 view could name, or None. Needs a released gene: the specification's match is of term set and gene."""
    if not view.genes or not view.terms:
        return None
    covered: set[str] = set()
    for term in view.terms:
        covered |= corpus.ontology.closure_of(term) or {term}
    for record in corpus.records:
        if is_consistent(record, view.terms, view.genes, view.sex) and record.own <= covered and record.own and set(record.genes) & set(view.genes):
            return record.id
    return None


def score_view(corpus: CorpusIndex, view: FieldView, tau: float, max_level: str = MAX_LADDER_LEVEL) -> Scoring:
    """Score a view at g0, g1 and g3 (up to `max_level`) against the corpus."""
    levels: list[LevelScore] = []
    for level in LADDER_EVALUATED:
        terms = view.terms if level != "g3" else _organ_terms(corpus, view.terms)
        genes = view.genes if level == "g0" else ()
        levels.append(LevelScore(level, terms, genes, count_consistent(corpus, terms, genes, view.sex)))
        if level == max_level:
            break
    need = need_for(tau)
    passing = next((item.level for item in levels if item.k_hat >= need), None)
    return Scoring(tuple(levels), public_match(corpus, view), passing, need)


def risk_score(k_hat: Optional[int]) -> float:
    """1/k_hat rounded to four places; 1.0 when k_hat is null or 0 (fail closed)."""
    return 1.0 if not k_hat else round(1.0 / k_hat, 4)
