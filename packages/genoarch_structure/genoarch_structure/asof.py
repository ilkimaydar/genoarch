"""Dated knowledge (backlog task 13): the as-of rules of spec section 6, as small pure functions.

What is exact: an experimental entry is kept only when its initial release date is at most D. What is approximate: a later revision may have
changed coordinates (flag `pdb_revised_after_asof`), and the current model of the structure database may postdate D, in which case `asof_exact` is
false because per-version dates are UNVERIFIED and no older version is resolved here. The cutoff table (`config.PREDICTOR_CUTOFFS`) holds the
predictor cutoffs on record; a predictor whose cutoff is not on record cannot be tested for contamination and says so.
"""

from collections.abc import Iterable
from datetime import date

from .config import PREDICTOR_CUTOFFS
from .evidence import AfdbCandidate, PdbCandidate


def pdb_released_by(candidate: PdbCandidate, asof: date) -> bool:
    """True when the entry's initial release date is at most the as-of date."""
    return candidate.initial_release_date <= asof


def pdb_revised_after_asof(candidate: PdbCandidate, asof: date) -> bool:
    """True when the entry was revised after the as-of date, so its coordinates may differ from what existed on that date."""
    return candidate.revision_date is not None and candidate.revision_date > asof


def afdb_asof_exact(candidate: AfdbCandidate, asof: date) -> bool:
    """False when the current model was created after the as-of date (older versions are not resolved)."""
    return candidate.model_created <= asof


def training_cutoff(predictor: str) -> date | None:
    """The training cutoff on record for a predictor key, or None when the spec gives no day (or no cutoff)."""
    return PREDICTOR_CUTOFFS.get(predictor, (None, ""))[0]


def predictor_postdates_asof(predictor: str, asof: date, target_release_dates: Iterable[date]) -> bool:
    """True when a structure of the target was released after the as-of date but by the predictor's cutoff: the predictor may have seen the future."""
    cutoff = training_cutoff(predictor)
    return cutoff is not None and any(asof < released <= cutoff for released in target_release_dates)
