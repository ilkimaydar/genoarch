"""Per-adapter policy: documented rate limit, terms, licence class, egress level and what is not verified.

Every statement carries the plan section or register row it came from. A statement with no such source is listed in
`unverified`. The notes are copied into each result's `terms_note` and `licence_note`.
"""

from __future__ import annotations

from dataclasses import dataclass

E0 = "E0"
E1 = "E1"
E2 = "E2"
E3 = "E3"
EGRESS_LEVELS = (E0, E1, E2, E3)
"""SF3 section 4.6 and S02: E0 nothing leaves; E1 a gene or region; E2 variant strings only; E3 the scored view (HPO terms would be E3)."""

LICENCE_CLASSES = ("A", "B", "C", "D")
"""A10 section 4.1: A open, B attribution, C share-alike, D restricted or unverified."""


@dataclass(frozen=True)
class AdapterPolicy:
    """What a caller must know before using an adapter. `host` and `min_interval_s` are None for the AlphaFold Server preparer (no HTTP)."""

    source: str
    host: str | None
    base_url: str | None
    min_interval_s: float | None
    rate_limit_note: str
    terms_note: str
    licence_note: str
    licence_class: str
    egress_level: str
    egress_note: str
    auth_note: str
    plan_sections: tuple[str, ...]
    unverified: tuple[str, ...]
    licence_taint: str | None = None

    def __post_init__(self) -> None:
        if self.licence_class not in LICENCE_CLASSES:
            raise ValueError("licence_class must be one of A, B, C, D")
        if self.egress_level not in EGRESS_LEVELS:
            raise ValueError("egress_level must be one of E0, E1, E2, E3")
        if not self.plan_sections:
            raise ValueError("a policy must name the plan sections it came from")
