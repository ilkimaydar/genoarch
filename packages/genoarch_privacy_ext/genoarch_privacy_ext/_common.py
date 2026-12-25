"""Shared constants of the extension: the synthetic notice, the DEFAULT_ASSUMED registry and small helpers.

SF3 section 10 leaves six decisions to the project owner (D-SF3-1 to D-SF3-6) and flags two licence readings (F3-03, F3-07). The owner has decided none of
them. Each default below is the specification's own recommended default, held in one named constant, and every output that depends on one carries the
label `DEFAULT_ASSUMED` with the decision id (`assumption_stamp`). A test per default shows that another value changes the output.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Final

from genoarch_privacy import HASH_SCOPE, TAU_DEFAULT

SYNTHETIC_NOTICE: Final = "SYNTHETIC, not a real person"
DEFAULT_ASSUMED: Final = "DEFAULT_ASSUMED"
UNVERIFIED: Final = "UNVERIFIED"

# D-SF3-1 (PHI policy for note text), recommended default A: text never leaves the browser; `send_text_to_server` stays off.
TEXT_TO_SERVER_DEFAULT: Final = False
# D-SF3-2 (where tau lives), recommended default (a): `reid_tau` on the governance record, default 0.05. Read from genoarch_privacy.
TAU_ASSUMED: Final = TAU_DEFAULT
# D-SF3-6 (stored tokens), recommended default (c): keyed HMAC per account. Read from genoarch_privacy.
HASH_SCOPE_ASSUMED: Final = HASH_SCOPE
# F3-03 (licence: disease names) and F3-07 (licence: data terms): read from a fixture only; the terms are not read, so the status stays UNVERIFIED.
LICENCE_STATUS_DEFAULT: Final = UNVERIFIED


@dataclass(frozen=True)
class Assumption:
    """One owner decision (or licence reading) that the code builds under the specification's recommended default."""

    decision_id: str
    topic: str
    default: str
    constant: str
    tasks: tuple[str, ...]


ASSUMPTIONS: Final = (
    Assumption(
        "D-SF3-1",
        "PHI policy for note text",
        "option A: text stays in the browser; send_text_to_server off",
        "TEXT_TO_SERVER_DEFAULT",
        ("F3-10", "F3-12"),
    ),
    Assumption("D-SF3-2", "where tau lives", "option (a): reid_tau on the governance record, default 0.05", "TAU_ASSUMED", ("F3-01", "F3-08", "F3-14")),
    Assumption("D-SF3-6", "stored tokens", "option (c): keyed HMAC per account, no cross-account dedup", "HASH_SCOPE_ASSUMED", ("F3-11", "F3-12")),
    Assumption(
        "LICENCE-F3-03",
        "licence of disease names (eponym guard)",
        "read from a fixture only; status UNVERIFIED",
        "LICENCE_STATUS_DEFAULT",
        ("F3-03",),
    ),
    Assumption(
        "LICENCE-F3-07",
        "licence of Phenopacket Store data terms (corpus)",
        "read from a fixture only; status UNVERIFIED",
        "LICENCE_STATUS_DEFAULT",
        ("F3-07",),
    ),
)


def assumption_stamp(*decision_ids: str) -> dict[str, Any]:
    """The label that an output built under defaults carries: `{"label": "DEFAULT_ASSUMED", "decisions": [...]}` (ids sorted, so the bytes are stable)."""
    known = {a.decision_id for a in ASSUMPTIONS}
    unknown = sorted(set(decision_ids) - known)
    if unknown:
        raise ValueError("unknown decision id: " + ", ".join(unknown))
    return {"label": DEFAULT_ASSUMED, "decisions": sorted(set(decision_ids))}
