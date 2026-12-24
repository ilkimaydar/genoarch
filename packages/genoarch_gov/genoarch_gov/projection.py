"""The stage-facing projection of a governance record (SF1 section 2: "enums and the hash; no legal basis, attestations or register detail").

A stage receives a `StageView`: enums, two booleans and the record hash. It holds no reference to the record, has no `__dict__`, and cannot be
given new attributes. What a stage may do with the case is decided by `gov.check`, not by reading these fields; they exist so that a stage can
choose its path (for example the browser path when the ceiling is E0) and stamp its rows with the governance hash.

Left out on purpose: `governance_id` (the run request carries it), `processors_allowed` (the gate answers "is this processor listed"),
`contains` flags other than `free_text`, attestations, the legal basis, the access register and the use limits.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .loader import load_or_raise

PROJECTION_FIELDS: tuple[str, ...] = (
    "governance_hash", "status", "data_class", "deployment_kind", "egress_ceiling", "generative_model_use", "retention_class",
    "licence_mode", "sharing_level", "operator_profile", "controlled_access", "contains_free_text",
)


@dataclass(frozen=True, slots=True)
class StageView:
    """Read-only view for stages. Every field is a short enum value, a small integer, a boolean or the 64-character record hash."""

    governance_hash: str
    status: str
    data_class: str
    deployment_kind: str
    egress_ceiling: str
    generative_model_use: str
    retention_class: str
    licence_mode: str
    sharing_level: int
    operator_profile: str
    controlled_access: bool
    contains_free_text: bool

    def as_dict(self) -> dict[str, Any]:
        return {name: getattr(self, name) for name in PROJECTION_FIELDS}


def project(record: Any) -> StageView:
    """The projection of a record. Raises `RecordRejected` (with a GOV_* code) when the record does not load or does not match its hash."""
    rec = load_or_raise(record)
    return StageView(
        governance_hash=rec.audit.entry_hash,
        status=rec.status,
        data_class=rec.data_class,
        deployment_kind=rec.deployment_kind,
        egress_ceiling=rec.egress_ceiling,
        generative_model_use=rec.generative_model_use,
        retention_class=rec.retention.retention_class,
        licence_mode=rec.licence.licence_mode,
        sharing_level=rec.platform_uses.sharing_level,
        operator_profile=rec.operator.operator_profile,
        controlled_access=rec.controlled_access,
        contains_free_text=rec.contains.free_text,
    )
