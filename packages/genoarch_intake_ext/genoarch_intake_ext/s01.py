"""S19 to S01 (Step 1, phenotype ranking): the term list, the disease-source choice and the context S01 has no slot for.

S19 `feeds.s01` gives counts and flags; the term list stays in `CaseSpec.phenotype_terms` (IFC01-S01TERMS), so the adapter takes the case and the result.
S01 has a per-term source only, no case-level source, review age or may-run flag (IFC01-S01SRC), so those travel beside the S01 input as `context` and
are never read as an S01 abstention: S19 warns at fewer than three present terms (R04) while S01 still runs at two (IFC01-S01THRESH).
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Annotated, Literal, Optional

from genoarch_schema import CaseSpec, TriageResult
from pydantic import StringConstraints

from ._feeds import read_feed
from ._models import StrictModel
from .policy import DEFAULT_POLICY, AdapterAbstention, AdapterPolicy, abstain

if TYPE_CHECKING:
    from genoarch_phenotyping import Finding

HpoId = Annotated[str, StringConstraints(pattern=r"^HP:[0-9]{7}$")]
_KEYS = ("may_run", "n_present", "n_absent", "onset_known", "phenotype_source", "review_age_years")


class S01Term(StrictModel):
    """One term in S01's form: `id` and `excluded` (S01 section 2 `hpo_terms`; IFC01 adapter A15 renames `hpo_id` and `status`)."""

    id: HpoId
    excluded: bool


class S01Context(StrictModel):
    """What S19 knows about the phenotype that S01 has no slot for. Carried beside the input, not inside it."""

    may_run: bool
    n_present: int
    n_absent: int
    onset_known: bool
    phenotype_source: str
    review_age_years: Optional[int]
    thin_phenotype: bool


class S01Feed(StrictModel):
    """What S19 hands S01: the term list, the universe word and the context flags (R04 thin-phenotype is carried beside the terms)."""

    terms: list[S01Term]
    universe: Optional[Literal["all", "omim"]]
    context: Optional[S01Context]
    abstention: Optional[AdapterAbstention] = None


def _held(abstention: AdapterAbstention) -> S01Feed:
    return S01Feed(terms=[], universe=None, context=None, abstention=abstention)


def universe_for_s01(universe: list[str], policy: AdapterPolicy = DEFAULT_POLICY) -> Optional[Literal["all", "omim"]]:
    """The list of disease sources of the case as S01's `all` or `omim`; None when the owner chose to refuse any list but OMIM alone."""
    if list(universe) == ["OMIM"]:
        return "omim"
    return "all" if policy.other_universe_lists == "ALL" else None


def to_s01(case: CaseSpec, result: TriageResult, policy: AdapterPolicy = DEFAULT_POLICY) -> S01Feed:
    """The S01 feed of a case and its S19 result: terms from the case, context from `feeds.s01`, abstention when the intake is held or a list is refused."""
    feed, abstention = read_feed(result, "s01", _KEYS)
    if feed is None:
        return _held(abstention or abstain("ADAPT_FEED_SHAPE"))
    universe = universe_for_s01(list(case.universe), policy)
    if universe is None:
        return _held(abstain("ADAPT_UNIVERSE_LIST_NOT_MAPPED"))
    thin = any(item.rule == "R04" and item.status == "MISSING" for item in result.checklist)
    context = S01Context(
        may_run=bool(feed["may_run"]), n_present=int(feed["n_present"]), n_absent=int(feed["n_absent"]), onset_known=bool(feed["onset_known"]),
        phenotype_source=str(feed["phenotype_source"]), review_age_years=feed["review_age_years"], thin_phenotype=thin,
    )
    terms = [S01Term(id=t.hpo_id, excluded=t.status == "excluded") for t in case.phenotype_terms]
    return S01Feed(terms=terms, universe=universe, context=context)


def findings(feed: S01Feed) -> "list[Finding]":
    """The terms as the `Finding` objects Step 1b takes (imported from `genoarch_phenotyping` at call time)."""
    from genoarch_phenotyping import Finding

    return [Finding(t.id, excluded=t.excluded) for t in feed.terms]
