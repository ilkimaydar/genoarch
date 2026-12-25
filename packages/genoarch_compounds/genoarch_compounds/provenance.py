"""Workflow events for the stage (A10 section 3.3 kinds, through `genoarch_prov`; backlog B9 "L3 edges ... hooks", SB10-03 refusal events).

The writer is `genoarch_prov.ProvenanceLog`, an append-only hash-chained log that this package composes by import and never edits. This module only
decides which
event follows which outcome: a result gives `stage_started` then `stage_succeeded`; an abstained or not-applicable result gives `stage_abstained`;
an upstream skip gives
`stage_skipped`; a stage error gives `stage_failed` or `stage_denied`. Each pinned resource gives one `resource_called` event. The clock is
injected (`at`), the run id is
given, and `detail` holds counts and codes only: no case content, no name and no identifier.
"""

from typing import Any, Optional, Sequence

from . import vocab
from .models import S11Output
from .treatment_reports.models import Out11e


def _digest(obj: Any) -> str:
    """`genoarch_schema.sha256_hex` canonicalises its argument itself, so the object is passed as it is (not as canonical text)."""
    from genoarch_schema import sha256_hex

    return sha256_hex(obj)


def output_digest(output: Any) -> str:
    """SHA-256 of the canonical JSON of an output (an S11Output model, an Out11e dictionary or any JSON-ready object)."""
    payload = output.model_dump(mode="json") if hasattr(output, "model_dump") else output
    return _digest(payload)


def s11_events(log: Any, output: S11Output, *, run_id: str, at: str, stage: str = vocab.STAGE_NAME) -> int:
    """Append the events for one S11 result to a `ProvenanceLog`; return how many were written."""
    written = 0
    log.append("stage_started", run_id=run_id, at=at, stage=stage)
    written += 1
    for resource in output.resources:
        pinned = {"name": resource.name, "version": resource.version, "licence_class": resource.licence_class}
        log.append("resource_called", run_id=run_id, at=at, stage=stage, detail=pinned)
        written += 1
    detail = {"decision": output.decision, "n_compounds": len(output.compounds), "n_below_floor": len(output.below_floor), "n_excluded": len(output.excluded)}
    if output.abstentions:
        detail["codes"] = ",".join(a.detail_code for a in output.abstentions)
    if output.decision == "abstain" and any(a.reason == "upstream_abstained" for a in output.abstentions):
        log.append("stage_skipped", run_id=run_id, at=at, stage=stage, detail=detail)
    elif output.decision in ("abstain", "not_applicable"):
        log.append("stage_abstained", run_id=run_id, at=at, stage=stage, detail=detail, output_hash=output_digest(output))
    else:
        log.append("stage_succeeded", run_id=run_id, at=at, stage=stage, detail=detail, output_hash=output_digest(output))
    return written + 1


def reading_list_events(log: Any, output: dict, *, run_id: str, at: str, stage: str = vocab.STAGE_NAME_11E) -> int:
    """Append the events for one 11e reading list.

    Each refusal is a stage event holding only the stage and the rule code (SB10 G05: no case content, no names).
    """
    Out11e.model_validate(output)
    log.append("stage_started", run_id=run_id, at=at, stage=stage)
    codes = ",".join(a["detail_code"] for a in output["abstentions"])
    detail = {"verdict": output["verdict"], "n_reports": len(output["reports"]), "n_excluded": len(output["excluded"])}
    if codes:
        detail["codes"] = codes
    if output.get("withheld"):
        detail["n_withheld"] = output["withheld"]["n"]
    kind = "stage_abstained" if output["verdict"] == "abstained" else "stage_succeeded"
    log.append(kind, run_id=run_id, at=at, stage=stage, detail=detail, output_hash=output_digest(output))
    return 2


def failure_event(log: Any, error: Any, *, run_id: str, at: str, stage: str = vocab.STAGE_NAME, detail: Optional[Sequence[str]] = None) -> None:
    """Append `stage_failed` or `stage_denied` for a StageError, with the reason only."""
    kind = "stage_denied" if getattr(error, "kind", "failed") == "denied" else "stage_failed"
    log.append(kind, run_id=run_id, at=at, stage=stage, detail={"reason": error.reason})
