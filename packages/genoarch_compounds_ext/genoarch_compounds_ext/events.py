"""Provenance events for the compound_profile and compound_exposure stages (SB10 section 2, G05 and G06; A10 section 3.3 kinds).

The writer is `genoarch_prov.ProvenanceLog` (composed by import, never edited). This module only decides which event follows which outcome. `detail`
holds counts and
codes only: no case content, no name and no identifier. The clock is injected (`at`) and the run id is given.
"""

from typing import Any, Dict

from genoarch_compounds.provenance import output_digest

from . import vocab


def _codes(out: Dict[str, Any]) -> str:
    found = [a["code"] for a in out.get("abstentions", [])]
    for item in out.get("compounds", []):
        found.extend(a["code"] for a in item.get("abstentions", []))
    return ",".join(sorted(set(found)))


def stage_events(log: Any, out: Dict[str, Any], *, run_id: str, at: str) -> int:
    """Append the events for one 12b, 14a or 12a output; return how many were written."""
    stage = out["stage"]
    if stage not in (vocab.STAGE_PROFILE, vocab.STAGE_EXPOSURE):
        raise ValueError("STAGE_NOT_KNOWN")
    log.append("stage_started", run_id=run_id, at=at, stage=stage)
    written = 1
    for resource in out.get("resources", []):
        log.append(
            "resource_called",
            run_id=run_id,
            at=at,
            stage=stage,
            detail={"name": resource["name"], "version": resource["version"], "licence_class": resource["licence_class"]},
        )
        written += 1
    detail = {"n_compounds": len(out.get("compounds", [])), "view": out.get("view", "12b")}
    codes = _codes(out)
    if codes:
        detail["codes"] = codes
    abstained = out.get("verdict") == "abstained"
    kind = "stage_abstained" if abstained else "stage_succeeded"
    log.append(kind, run_id=run_id, at=at, stage=stage, detail=detail, output_hash=output_digest(out))
    return written + 1


def denial_event(log: Any, *, run_id: str, at: str, stage: str, rule_id: str) -> None:
    """One event for an admission refusal: the stage and the rule code only (SB10 G05)."""
    log.append("stage_denied", run_id=run_id, at=at, stage=stage, detail={"rule_id": rule_id})
