"""S06 backlog task 11: abstention messages as platform envelopes, the L4 resolvers as tokens, and the wording-review state (research use only).

IMP28 holds the section 5 message texts (`genoarch_mechanism.abstain`). They carry free-text resolver actions and run to about 300 characters, while
the platform
envelope `genoarch_schema.Abstention` wants a lower-case token per action, a detail of at most 300 characters and an A10 reason (IFC04 themes TH12 and TH13,
default option a). This module converts without rewording: the sentence moves to `detail` (cut at a word, never in the middle of a number), each resolver text
becomes one token, the code gets its A10 reason, and the full message stays in `message_full`. A text with no token is refused, not guessed.

Clinician wording review (backlog flag) is an owner step. Under OD-055 (default A with the interim label of C) every message is `UNREVIEWED_DRAFT`
until a review
record covers stage S06; this module checks that a record exists and never reviews anything. LICENCE_GATE describes a module, not a stage outcome, so under TH14
option a it becomes a denial (`licence_forbids`) on the module row and stays out of the stage abstentions.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Optional

from genoarch_mechanism.models import AbstentionOut, ResolveStep
from genoarch_schema import Abstention, AbstentionReason, ResolveWith
from genoarch_schema.runs import Denial

from .defaults import ASSUMED, AssumedDefaults, theme_label
from .review import ReviewRecord, wording_status

S06_CODE_REASONS: dict[str, Optional[str]] = {
    "TISSUE_NOT_COVERED": "input_out_of_domain",
    "FAMILY_COVERAGE_LOW": "no_evidence_found",
    "INCONCLUSIVE": "below_threshold",
    "IMPLAUSIBLE_WITHHELD": "below_threshold",
    "LICENCE_GATE": None,
}
"""The A10 reason of each S06 code (IFC04 AM06, TH13 option a). The first four are IMP28's own picks, kept; LICENCE_GATE has none because it becomes a denial
(TH14 option a). The picks are the builder's and wait for owner confirmation (IFC04 says so)."""

_TOKENS: tuple[tuple[str, str], ...] = (
    ("name the affected tissue", "name_tissue_override"),
    ("add a single-cell or fetal dataset", "add_fetal_dataset"),
    ("RNA-seq from a clinically accessible tissue", "rnaseq_accessible_tissue"),
    ("enable a ", "enable_permitted_module"),
    ("supply data for the ", "supply_family_data"),
    ("add evidence from the ", "add_family_evidence"),
    ("more solved cases in stratum", "more_solved_cases"),
    ("owner decision on the operator profile", "owner_decision_operator"),
    ("use a permitted alternative module", "use_permitted_module"),
)
"""Resolver text (the start of it) to token. `more_solved_cases` carries the quantity. A text that matches none is refused."""
DETAIL_LIMIT = 300


class UnmappedResolver(ValueError):
    """A resolver action has no token: the closed list is the owner's (V04 SG-7, OD-044), so a new text is not turned into a token silently."""


def resolver_token(step: ResolveStep) -> ResolveWith:
    """One IMP28 resolver step as a platform `ResolveWith`."""
    for start, token in _TOKENS:
        if step.action.startswith(start):
            return ResolveWith(action=token, quantity=step.quantity)
    raise UnmappedResolver("no token for this resolver text")


def fit_detail(message: str, limit: int = DETAIL_LIMIT) -> str:
    """The message unchanged when it fits, else cut at the last space before `limit - 3` characters and closed with three dots (so at most `limit`)."""
    if len(message) <= limit:
        return message
    cut = message[: limit - 3].rsplit(" ", 1)[0].rstrip(" ,;:")
    return cut + "..."


@dataclass(frozen=True)
class Envelope:
    """One S06 abstention in platform form. Exactly one of `abstention` and `denial` is set."""

    code: str
    abstention: Optional[Abstention]
    denial: Optional[Denial]
    message_full: str
    truncated: bool
    wording_status: str
    labels: tuple[dict[str, str], ...]


def to_envelope(
    out: AbstentionOut, *, statistic: Optional[dict[str, float]] = None, reviews: Iterable[ReviewRecord] = (), settings: AssumedDefaults = ASSUMED
) -> Envelope:
    """Convert one IMP28 abstention. LICENCE_GATE becomes a denial; the four stage codes become `Abstention` with their A10 reason."""
    tokens = [resolver_token(step) for step in out.resolves_with]
    detail = fit_detail(out.message)
    status = wording_status(reviews, ["S06"], settings)
    labels = (*settings.labels("OD-055"), theme_label("TH12"), theme_label("TH13"))
    reason = S06_CODE_REASONS[out.code]
    if reason is None:
        denial = Denial(code="licence_forbids", detail=detail, resolves_with=tokens)
        return Envelope(out.code, None, denial, out.message, detail != out.message, status, (*labels, theme_label("TH14")))
    stat = {key: float(value) for key, value in statistic.items()} if statistic else None
    abstention = Abstention(reason=AbstentionReason(reason), detail=detail, code=out.code, statistic=stat, resolves_with=tokens)
    return Envelope(out.code, abstention, None, out.message, detail != out.message, status, labels)


def envelopes(outs: Sequence[AbstentionOut], reviews: Iterable[ReviewRecord] = (), settings: AssumedDefaults = ASSUMED) -> list[Envelope]:
    """Convert a verdict's abstentions in order."""
    reviews = tuple(reviews)
    return [to_envelope(out, reviews=reviews, settings=settings) for out in outs]
