"""One stage envelope for the report (IFC02 adapters AD13 and AD25 at the report boundary; theme TH11 and TH14; rows IF02-059, IF02-061, IF02-065).

The S17 report reads one record per stage. Its `output_hash` is the hash of the record itself (without that field), written with the `sha256:` prefix that the
report's own checks recompute; the stage's own digest (bare hex, from the stage's output) travels inside the payload as `stage_output_hash`. A DENIED stage
has no
output hash at all (rule RN-04): the envelope carries the denial in its payload and no hash.
"""

from __future__ import annotations

from typing import Any, Iterable, Mapping, Optional

from genoarch_report import sha_obj
from genoarch_report.model import Envelope
from pydantic import ValidationError

from .codes import HandoffRefusal
from .provenance import prov_seqs

NO_HASH_STATUSES = ("DENIED", "SKIPPED", "FAILED", "BLOCKED")  # RN-04: a hash exists only for SUCCEEDED and ABSTAINED


def make_envelope(
    stage: str,
    status: str,
    payload: Mapping[str, Any],
    *,
    abstentions: Iterable[Mapping[str, Any]] = (),
    risk_ledger: Optional[Mapping[str, Any]] = None,
    pins: Iterable[int] = (),
    prov_events: Iterable[Any] = (),
    model_version: Optional[str] = None,
) -> dict[str, Any]:
    """A report envelope as a plain dictionary, validated against the report's `Envelope` model and sealed with the report's own hash unless the status
    forbids one."""
    body: dict[str, Any] = {
        "stage": stage,
        "status": status,
        "research_use_only": True,
        "abstentions": [dict(a) for a in abstentions],
        "risk_ledger": dict(risk_ledger)
        if risk_ledger is not None
        else {"stage": stage, "guarantee": "none", "stratum": None, "n_cal": None, "alpha_spent": None},
        "pins": sorted(set(pins)),
        "prov_events": prov_seqs(list(prov_events)),
        "model_version": model_version,
        "payload": dict(payload),
    }
    if status not in NO_HASH_STATUSES:
        body["output_hash"] = sha_obj(body)
    try:
        Envelope.model_validate(body)
    except ValidationError:
        raise HandoffRefusal("HR-PIN-FORM") from None
    return body


def abstention_for_report(abstention: Any) -> dict[str, Any]:
    """A schema `Abstention` as the A10-shaped dictionary the report's ledger reads: reason, detail, statistic, next_action (the first resolving token),
    code, steps."""
    steps = [{"action": step.action, **({"quantity": step.quantity} if step.quantity is not None else {})} for step in abstention.resolves_with]
    return {
        "reason": abstention.reason.value,
        "detail": abstention.detail,
        "statistic": abstention.statistic,
        "next_action": steps[0]["action"] if steps else None,
        "code": abstention.code,
        "resolves_with": steps,
    }


__all__ = ["NO_HASH_STATUSES", "abstention_for_report", "make_envelope"]
