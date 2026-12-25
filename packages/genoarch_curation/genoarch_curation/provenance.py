"""Stage events for the four SB4 rows, written through `genoarch_prov` (composition: the log, its hash chain and its event kinds are that package's).

Each row appends `stage_started` and then `stage_succeeded` or `stage_abstained` with the SHA-256 of the row's canonical output and a few counts. The caller
passes the run id and the time; nothing here reads a clock. The 4g decisions themselves are not provenance events: they live in the workspace's own chained
history, which this module does not touch.
"""

from __future__ import annotations

from typing import Any, Dict, List, Mapping

from genoarch_prov import ProvenanceLog
from genoarch_schema import sha256_hex

STAGES: Mapping[str, str] = {"4b": "sb4_4b_splice", "4e": "sb4_4e_mechanism", "4f": "sb4_4f_bridge", "4g": "sb4_4g_curation"}


def is_abstained(row: str, output: Mapping[str, Any]) -> bool:
    """True when a row produced no usable result: every variant of 4b abstained, every gene of 4e lacks a mechanism, 4f has no draft but a need or a block.
    4g never abstains: it waits for a person."""
    if row == "4b":
        return bool(output["variants"]) and all(v["abstentions"] for v in output["variants"])
    if row == "4e":
        return bool(output["genes"]) and all(any(a["code"] == "MECHANISM_UNKNOWN" for a in g["abstentions"]) for g in output["genes"])
    if row == "4f":
        return not output["drafts"] and bool(output["needs"] or output["blocked"])
    return False


def _counts(row: str, output: Mapping[str, Any]) -> Dict[str, int]:
    if row == "4b":
        return {"variants": len(output["variants"]), "abstained": sum(1 for v in output["variants"] if v["abstentions"])}
    if row == "4e":
        return {"genes": len(output["genes"]), "abstentions": sum(len(g["abstentions"]) for g in output["genes"])}
    if row == "4f":
        return {"drafts": len(output["drafts"]), "needs": len(output["needs"]), "blocked": len(output["blocked"])}
    return {"counted": len(output["replay"]["counted"]), "pending": len(output["pending"])}


def record_stage(log: ProvenanceLog, row: str, output: Mapping[str, Any], *, run_id: str, at: str) -> List[Dict[str, Any]]:
    """Append the two events of one row to a `genoarch_prov.ProvenanceLog` and return them. Raises `KeyError` for an unknown row."""
    stage = STAGES[row]
    started = log.append("stage_started", run_id=run_id, at=at, stage=stage)
    kind = "stage_abstained" if is_abstained(row, output) else "stage_succeeded"
    finished = log.append(kind, run_id=run_id, at=at, stage=stage, output_hash=sha256_hex(output), detail={"row": row, **_counts(row, output)})
    return [started, finished]
