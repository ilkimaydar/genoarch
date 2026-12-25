"""S10 backlog task 12 add-on: whether an AlphaFold Server or AF3-weights upload is admitted at all (decision S10-D8). Research use only.

The IMP43 package already builds the licence taint and the consumer check (class D path, backlog task 12). The open question the spec leaves to the owner
(decision S10-D8, `OD-022`) is whether such uploads are accepted in the first release. This module is the switch. Default (DEFAULT_ASSUMED, key
`user_prediction_upload`): refuse. The refusal is a `Denial` with code `licence_forbids` (VER16-D1, SF6 section 4.1), the same code the downstream refusal
uses. The alternative `accept_class_d_tainted` returns the class D path: shown with its confidence, never stored, with the taints attached and the
downstream refusals listed. No request is ever sent from here; there is no transport argument.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, get_args

from genoarch_schema import ResolveWith
from genoarch_schema.runs import Denial
from genoarch_structure import licence as s10_licence
from genoarch_structure.config import ORIGIN_TAINTS
from genoarch_structure.contract import Origin

from .defaults import DEFAULT_SETTINGS, Settings

KNOWN_ORIGINS = frozenset(get_args(Origin))
DOWNSTREAM_STEPS = ("docking", "screening", "s11_retrieval", "s12_screening", "healthcare_decision")


@dataclass(frozen=True)
class Admission:
    admitted: bool
    origin: str
    licence_class: str
    use_restrictions: tuple[str, ...]
    persist: bool
    denial: Denial | None
    downstream: dict[str, str]
    requests_sent: int
    assumptions: tuple[dict[str, Any], ...]

    def as_json(self) -> dict[str, Any]:
        return {
            "admitted": self.admitted,
            "origin": self.origin,
            "licence_class": self.licence_class,
            "use_restrictions": list(self.use_restrictions),
            "persist": self.persist,
            "denial": None if self.denial is None else {"code": self.denial.code, "detail": self.denial.detail},
            "downstream": dict(self.downstream),
            "requests_sent": self.requests_sent,
            "assumptions": list(self.assumptions),
        }


def admit_user_structure(origin: str, settings: Settings = DEFAULT_SETTINGS) -> Admission:
    """Decide on one user-supplied structure by its declared origin. A value outside the `Origin` list (an empty, missing or misspelt origin) is
    rejected before the switch is read, because a refusal that keys on the origin name would otherwise admit the upload (VER22-011); the message
    never repeats the value."""
    if origin not in KNOWN_ORIGINS:
        raise ValueError("origin is not one of the known origin values")
    taints = tuple(s10_licence.taints_for(origin))
    assumptions = tuple(settings.assumptions(["user_prediction_upload"]))
    if origin in ORIGIN_TAINTS and settings.user_prediction_upload == "refuse":
        denial = Denial(
            code="licence_forbids",
            detail=f"uploads of origin {origin} are not accepted in the first release (decision S10-D8); no request was sent",
            resolves_with=[ResolveWith(action="supply_own_structure")],
        )
        return Admission(False, origin, "D", taints, False, denial, {}, 0, assumptions)
    downstream = {}
    for step in DOWNSTREAM_STEPS:
        refusal = s10_licence.consumer_denial(list(taints), step)
        downstream[step] = "DENIED licence_forbids" if refusal is not None else "not restricted by a taint the spec names"
    return Admission(True, origin, "D", taints, s10_licence.may_persist("D"), None, downstream, 0, assumptions)
