"""Provenance events for a run of S02, written with `genoarch_prov.ProvenanceLog` (A10 section 3.3 event kinds, composed by import).

The events hold counts, codes and pinned-resource facts only: never a genotype, a coordinate, a sample name or a hash of the file (an unkeyed hash of
genotype data is an
identifying code, S02 section 4.1). The caller supplies `run_id` and the time `at`; nothing here reads a clock.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Optional

from genoarch_prov import ProvenanceLog

STAGE_NAME = "variant_ingest_qc"
ACTIVITY = "stage:variant_ingest_qc@0.1.0"


def start_event(log: ProvenanceLog, *, run_id: str, at: str, params_hash: str) -> dict[str, Any]:
    """`stage_started`: the thresholds hash is the only parameter record."""
    return log.append(
        "stage_started", run_id=run_id, at=at, stage=STAGE_NAME, activity=ACTIVITY, params_hash=params_hash, detail={"synthetic_only_release": True}
    )


def finish_events(
    log: ProvenanceLog,
    *,
    run_id: str,
    at: str,
    params_hash: str,
    output_hash: str,
    verdict: str,
    qc_tier: Optional[str],
    abstention_codes: Sequence[str],
    record_counts: Mapping[str, int],
    used: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """`stage_succeeded` or `stage_abstained`, then `report_emitted` with the output hash of the canonical report."""
    detail: dict[str, Any] = {"verdict": verdict, "qc_tier": qc_tier, "abstention_codes": list(abstention_codes), "records": dict(record_counts)}
    kind = "stage_succeeded" if verdict == "pass" else "stage_abstained"
    events = [
        log.append(
            kind,
            run_id=run_id,
            at=at,
            stage=STAGE_NAME,
            activity=ACTIVITY,
            params_hash=params_hash,
            output_hash=output_hash,
            used=[dict(u) for u in used],
            detail=detail,
        ),
        log.append("report_emitted", run_id=run_id, at=at, stage=STAGE_NAME, output_hash=output_hash, detail={"egress_checked": True}),
    ]
    return events
