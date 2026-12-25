"""Provenance events for the SB3 stages, written through `genoarch_prov` (A10 section 3.3 event kinds; nothing here edits that package).

Each public run function is one implemented stage group, so one started event and one succeeded or abstained event are written per call, named for the last
stage of the group, with the merged stage names in `detail`. Times and the run id are passed in; this module reads no clock.
"""

from __future__ import annotations

from typing import Any, Dict, Sequence

from genoarch_prov import ProvenanceLog
from pydantic import BaseModel

from .common import digest_of, dump

STAGE_GROUPS: Dict[str, Sequence[str]] = {
    "mt_evidence": ("mt_ingest", "mt_qc", "mt_evidence"),
    "validity_resolve": ("validity_resolve",),
    "lit_triage": ("lit_retrieve", "lit_triage"),
}
STAGE_VERSION = "0.1.0"


def record_stage(log: ProvenanceLog, *, run_id: str, at: str, stage: str, params: BaseModel, output: Any) -> int:
    """Append `stage_started` and then `stage_succeeded` or `stage_abstained` for one run function; returns the number of events written (2).

    `output` is an S4aOutput, S4cOutput or S4dOutput: its verdict decides the second kind and its body digest becomes the event's `output_hash`.
    """
    if stage not in STAGE_GROUPS:
        raise ValueError("stage must be one of " + ", ".join(sorted(STAGE_GROUPS)))
    activity = f"stage:{stage}@{STAGE_VERSION}"
    log.append("stage_started", run_id=run_id, at=at, stage=stage, activity=activity, params_hash=digest_of(dump(params)))
    kind = "stage_abstained" if output.verdict == "abstained" else "stage_succeeded"
    detail = {"verdict": output.verdict, "merged_stages": list(STAGE_GROUPS[stage]), "abstention_codes": sorted({a.code for a in output.abstentions})}
    log.append(kind, run_id=run_id, at=at, stage=stage, activity=activity, output_hash=output.output_digest, detail=detail)
    return 2
