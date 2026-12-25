"""Provenance events for one run, written through `genoarch_prov.ProvenanceLog` (A10 §3.3 kinds; the log, its hash chain and its validation are that package's).

`record_run` appends, for each of the four implemented stage names, a `stage_started` event and a `stage_succeeded` or `stage_abstained` event, one
`resource_called` event
per injected replay table, and a closing `run_finished`. Times and the run id are passed in: nothing here reads a clock or makes an id. Hashes are of the
stage's own output
section as canonical JSON. No input text, case label or file name is written: the detail holds counts and codes only.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from genoarch_prov import ProvenanceLog, sha256_hex

from .constants import STAGE_NAMES


def _sections(output: Mapping[str, Any]) -> dict[str, Any]:
    """The part of the output that each stage produced."""
    return {
        "sv_ingest": {"qc": output["qc"]},
        "sv_annotate": {
            "events": [{k: e[k] for k in ("id", "genes", "freq", "dosage", "dosage_flags", "flags", "recurrent_regions")} for e in output["events"]]
        },
        "cnv_score": {"cnv": [e["cnv"] for e in output["events"]], "abstentions": output["abstentions"]},
        "sv_rank": {"shortlist": output["shortlist"], "unranked": output["unranked_events"]},
    }


def record_run(log: ProvenanceLog, output: Mapping[str, Any], *, run_id: str, at: str) -> list[dict[str, Any]]:
    """Append the run's events to `log` and return them. `at` is one UTC time `YYYY-MM-DDTHH:MM:SS[.f]Z` used for every event (the log validates it)."""
    written: list[dict[str, Any]] = [log.append("run_started", run_id=run_id, at=at, detail={"stage": output["stage"], "label": output["label"]})]
    for resource in output["resources"]:
        written.append(
            log.append("resource_called", run_id=run_id, at=at, detail={"resource": resource["name"], "version": resource.get("version"), "replay": True})
        )
    sections = _sections(output)
    abstained = output["verdict"] == "abstained"
    for name in STAGE_NAMES[:4]:
        written.append(log.append("stage_started", run_id=run_id, at=at, stage=name))
        digest = sha256_hex(sections[name])
        kind = "stage_abstained" if abstained else "stage_succeeded"
        detail: dict[str, Any] = {"abstentions": len(output["abstentions"])} if name == "cnv_score" else {}
        written.append(log.append(kind, run_id=run_id, at=at, stage=name, output_hash=digest, detail=detail))
    written.append(log.append("run_finished", run_id=run_id, at=at, detail={"status": output["verdict"]}))
    return written
