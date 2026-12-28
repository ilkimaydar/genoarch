"""Case similarity (5c): the symmetric best-match average of Resnik similarity, and the shared and differing features of a pair.

Spec section 4.2: "Symmetric best-match average of Resnik similarity, the information content of the deepest common ancestor ... The score is a
similarity, not a probability." Spec section 4.5: a feature is shared when "the best partner's common ancestor holds at least half the term's own
information" (the spec calls the half "my pick"). Both functions are pure.
"""

from __future__ import annotations

from typing import Sequence

from .ontology import IcTable
from .vocab import MAX_LISTED_FEATURES, SHARED_FRACTION, STRATA


def stratum_of(n_terms: int) -> str:
    """Size stratum of a query of `n_terms` folded present terms (spec section 4.4). Below four terms there is no stratum: raises ValueError."""
    if n_terms < 4:
        raise ValueError("a stratum starts at four terms")
    return STRATA[0] if n_terms <= 5 else STRATA[1] if n_terms <= 8 else STRATA[2] if n_terms <= 12 else STRATA[3]


def score(ic: IcTable, query: Sequence[str], case: Sequence[str]) -> float:
    """0.5 * (mean over query terms of the best similarity to a case term + mean over case terms of the best similarity to a query term)."""
    if not query or not case:
        return 0.0
    query_side = sum(max(ic.similarity(term, other) for other in case) for term in query) / len(query)
    case_side = sum(max(ic.similarity(term, other) for term in query) for other in case) / len(case)
    return 0.5 * (query_side + case_side)


def shared_and_differing(
    ic: IcTable, query: Sequence[str], case: Sequence[str], *, fraction: float = SHARED_FRACTION, cap: int = MAX_LISTED_FEATURES
) -> tuple[list[dict[str, object]], list[str], list[str]]:
    """Shared pairs (`query_term`, `case_term`, `sim`), query-only terms and case-only terms, each list cut to `cap`.

    A query term is shared when its best case partner (ties go to the smaller id) has a similarity of at least `fraction` of the term's own IC;
    a case term is case-only when its best query partner falls below that fraction of the case term's IC. The cap of five follows the reference
    scorer of the examples; the spec text names no cap (UNVERIFIED).
    """
    shared: list[dict[str, object]] = []
    query_only: list[str] = []
    case_only: list[str] = []
    for term in query:
        partner = max(sorted(case), key=lambda other: ic.similarity(term, other))
        value = ic.similarity(term, partner)
        if value >= fraction * ic.ic(term):
            shared.append({"query_term": term, "case_term": partner, "sim": round(value, 3)})
        else:
            query_only.append(term)
    for term in case:
        partner = max(sorted(query), key=lambda other: ic.similarity(other, term))
        if ic.similarity(partner, term) < fraction * ic.ic(term):
            case_only.append(term)
    return shared[:cap], query_only[:cap], case_only[:cap]
