"""S19 to S03 (annotation and inheritance filtering): the ancestry source, the family presence flags and the prior-negative test ids.

S03 takes `ancestry.source` as self, inferred or unknown (IFC01-X_S19S03). S19 has DECLARED_SELF, DECLARED_FROM_LAB, NOT_DECLARED and DECLINED. The map
below is the IFC01 sketch A17 (UNVERIFIED): no spec writes it. DECLARED_FROM_LAB has no S03 word, so by default it is refused with a code (a
DEFAULT_ASSUMED choice, TH17); `AdapterPolicy(ancestry_from_lab="AS_UNKNOWN")` passes it as unknown instead. Weights are never invented: they come from S02's
proximity labels through a table that no spec has written (IFC01-S03ANC), so `Ancestry.weights` stays empty. S03 has no slot for `prior_negative_test_ids`, so
they travel beside the input.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Literal, Optional

from genoarch_schema import TriageResult

from ._feeds import read_feed
from ._models import StrictModel
from .policy import DEFAULT_POLICY, AdapterAbstention, AdapterPolicy, abstain

if TYPE_CHECKING:
    from genoarch_annotate.inputs import Ancestry

_KEYS = ("parents_available", "affected_relatives", "parental_consanguinity", "pedigree", "ancestry_status", "prior_negative_test_ids")
ANCESTRY_SOURCE_OF = {"DECLARED_SELF": "self", "NOT_DECLARED": "unknown", "DECLINED": "unknown"}  # IFC01 sketch A17, UNVERIFIED


class S03Family(StrictModel):
    """The four presence flags of the intake. The PED rows for S03's `pedigree` come from the case, not from here."""

    parents_available: str
    affected_relatives: str
    parental_consanguinity: str
    pedigree: str


class S03Feed(StrictModel):
    """What S19 hands S03: the ancestry source word, the family block and the ids of prior tests that came back negative."""

    ancestry_source: Optional[Literal["self", "inferred", "unknown"]]
    family: Optional[S03Family]
    prior_negative_test_ids: list[str]
    abstention: Optional[AdapterAbstention] = None


def ancestry_source(status: str, policy: AdapterPolicy = DEFAULT_POLICY) -> Optional[Literal["self", "unknown"]]:
    """S03's word for an S19 ancestry status; None for DECLARED_FROM_LAB when the policy refuses it and for a status not in the table (VER19-009)."""
    if status == "DECLARED_FROM_LAB":
        return "unknown" if policy.ancestry_from_lab == "AS_UNKNOWN" else None
    return ANCESTRY_SOURCE_OF.get(status) if isinstance(status, str) else None  # type: ignore[return-value]


def to_s03(result: TriageResult, policy: AdapterPolicy = DEFAULT_POLICY) -> S03Feed:
    """The S03 feed from `feeds.s03`: refused when the intake is held or when the ancestry statement has no word and the policy refuses it."""
    feed, abstention = read_feed(result, "s03", _KEYS)
    if feed is None:
        return S03Feed(ancestry_source=None, family=None, prior_negative_test_ids=[], abstention=abstention)
    status = str(feed["ancestry_status"])
    source = ancestry_source(status, policy)
    if source is None:  # the lab statement has its own code; a status the table does not hold is a feed this adapter cannot read
        code = "ADAPT_ANCESTRY_FROM_LAB_UNMAPPED" if status == "DECLARED_FROM_LAB" else "ADAPT_FEED_SHAPE"
        return S03Feed(ancestry_source=None, family=None, prior_negative_test_ids=[], abstention=abstain(code))
    family = S03Family(
        parents_available=str(feed["parents_available"]), affected_relatives=str(feed["affected_relatives"]),
        parental_consanguinity=str(feed["parental_consanguinity"]), pedigree=str(feed["pedigree"]),
    )
    return S03Feed(ancestry_source=source, family=family, prior_negative_test_ids=list(feed["prior_negative_test_ids"]))


def ancestry_for_s03(feed: S03Feed) -> "Optional[Ancestry]":
    """The `genoarch_annotate.Ancestry` record (source only, no weights); None when the feed abstained."""
    if feed.ancestry_source is None:
        return None
    from genoarch_annotate.inputs import Ancestry

    return Ancestry(source=feed.ancestry_source)
