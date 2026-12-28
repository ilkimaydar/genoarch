"""Licence gate (S20 §3 and §12; backlog S20-14, gate part only). The gate refuses a resource the spec has not cleared, and never accepts terms for anyone.

A resource passes when it is a SYNTHETIC replay fixture (its id starts with `synthetic`), or its policy row says it is usable without a decision, or a human
decision for it is recorded in `decisions`: a mapping from resource id to the decision's name, which must be the name its policy row gives (for example
`D-S20-1`). A decision is read, never made: no code path here sets one.
The AnnotSV end-to-end path (E3 upload on a worker) is NOT built.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Optional

from .constants import RESOURCE_POLICY, SYNTHETIC_RESOURCE_PREFIX


@dataclass(frozen=True)
class GateResult:
    """The outcome of one gate check: whether the resource may be used and, when not, the reason that fills the LICENCE_DENIED message."""

    resource: str
    allowed: bool
    reason: Optional[str]


def licence_gate(resource_id: str, decisions: Optional[Mapping[str, str]] = None) -> GateResult:
    """Check one resource id against `constants.RESOURCE_POLICY` and the recorded decisions."""
    if resource_id.startswith(SYNTHETIC_RESOURCE_PREFIX):
        return GateResult(resource_id, True, None)
    policy = RESOURCE_POLICY.get(resource_id)
    if policy is None:
        return GateResult(resource_id, False, "the resource is not in the licence policy of this step")
    klass, where, decision, usable = policy
    # A recorded decision opens the gate only when it is the decision this resource's policy row names (for example D-S20-1). Any other label, such as
    # "refused" or another resource's decision, leaves the gate shut, and a row that names no decision (terms UNVERIFIED) cannot be opened by a label.
    if usable or (decision is not None and (decisions or {}).get(resource_id) == decision):
        return GateResult(resource_id, True, None)
    needed = f"; it needs {decision}" if decision else ""
    return GateResult(resource_id, False, f"class {klass}, {where}{needed}")
