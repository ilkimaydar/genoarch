"""Owner decisions of SX2 section 10, as named constants that hold the spec's recommended option (SX2 section 10, "OWNER DECISION" paragraphs).

The owner has NOT decided any of them. Each constant carries the status ``RECOMMENDED_DEFAULT_OWNER_HAS_NOT_DECIDED``, the same convention as
``genoarch_gov.decisions``. Code in this package reads these constants (or a parameter that defaults to them) and never hard-wires the number, so a
different decision is a visible change to this file or to the argument a caller passes. SX2-D5 (bundle distribution) belongs to F6d (IMP32) and is not
listed. The numbers are the spec's own picks ("my pick" in SX2) and are UNVERIFIED as owner choices.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Tuple

STATUS = "RECOMMENDED_DEFAULT_OWNER_HAS_NOT_DECIDED"


@dataclass(frozen=True)
class OwnerDecision:
    """One open decision: the options the spec lists, the recommended one, and its status."""

    id: str
    topic: str
    options: Tuple[str, ...]
    recommended: str
    status: str = STATUS


SX2_D1 = OwnerDecision("SX2-D1", "R1 slices: (a) none; (b) seal and advisory lookup; (c) b plus verifier; (d) c plus a pilot batch", ("a", "b", "c", "d"), "b")
SX2_D2 = OwnerDecision("SX2-D2", "cohort size: (a) credits only; (b) cohort_max_cases per tier; (c) b plus cases a month", ("a", "b", "c"), "b")
SX2_D3 = OwnerDecision("SX2-D3", "holds: (a) whole cohort at admission; (b) per child run; (c) per stage", ("a", "b", "c"), "b")
SX2_D4 = OwnerDecision(
    "SX2-D4", "reviewer replay: (a) verify only; (b) own free account, public or synthetic input, five a day; (c) platform-paid", ("a", "b", "c"), "b"
)
SX2_D6 = OwnerDecision("SX2-D6", "per-member rows in F2a: (a) admins only; (b) none; (c) members see their own", ("a", "b", "c"), "a")
ALL_DECISIONS = (SX2_D1, SX2_D2, SX2_D3, SX2_D4, SX2_D6)

# SX2-D2 option (b): `cohort_max_cases` per tier (Free 0, Researcher 50, Lab 500; the spec's picks).
TIER_CASE_LIMITS: Dict[str, int] = {"free": 0, "researcher": 50, "lab": 500}

# SX2-D3 option (b): the hold is placed when a child run starts and released when it ends; only this option is built.
HOLD_MODE = "per_child_run"

# SX2-D4 option (b): five replays a day per reviewer account (SX2 section 5, "sixth replay in a day"; the reference model's ReplayQuota(5)).
REPLAYS_PER_DAY = 5

# SX2 section 3: "60 lookups an hour (my pick)" for the seal register and its advisory table.
SEAL_LOOKUPS_PER_HOUR = 60

# SX2 section 4, F2a: a closed label list of up to 32 labels with ids CL-nn (my pick).
MAX_CLIENT_LABELS = 32

# SX2-D6 option (a): usage rows are visible to workspace and institution admins only; no per-member rows are built.
MEMBER_ROWS = "admins_only"


def decision_table() -> str:
    """The decisions as a small text table (id, recommended option, status), for the README and the report."""
    lines = ["id | recommended | status"]
    lines += [f"{d.id} | {d.recommended} | {d.status}" for d in ALL_DECISIONS]
    return "\n".join(lines)
