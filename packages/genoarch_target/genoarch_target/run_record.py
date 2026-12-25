"""Run record, provenance events and the stage envelope (SB9-04), composed from `genoarch_prov` and `genoarch_schema` by import.

`downstream_plan` says what the runner does after Step 9: S10 needs only the gene and still runs; S11 and S12 need a direction, so they are SKIPPED with
`upstream_abstained` when S09 abstains (SB9 D3, A10 section 9.8). A hold is written to the run record, not only the response (V04-02).
`record_provenance` appends `stage_started` and `stage_succeeded` or `stage_abstained` events to a caller-owned `ProvenanceLog` (the caller passes the
time stamps; nothing here reads a clock). `to_stage_result` wraps an output in the platform's `StageResult` envelope (payload XOR abstention, with hashes).
"""

from __future__ import annotations

from typing import Any, Mapping

from genoarch_prov import ProvenanceLog
from genoarch_schema import Abstention, AbstentionReason, DeterminismClass, PinRef, ResolveWith, StageResult, canonical_json, make_stage_result, sha256_hex

from . import __version__
from .assess import TargetAssessment

STAGE_NAME = "target_assessment"
VALIDITY_CODES = ("VALIDITY_CONFLICT", "VALIDITY_LIMITED_OR_BELOW", "S09D-NOT_REPLAYABLE")


def output_digest(output: Mapping[str, Any]) -> str:
    """SHA-256 (hex) of the canonical JSON of an output: the `output_hash` of the stage event."""
    return sha256_hex(canonical_json(dict(output)))


def short_detail(message: str, limit: int = 300) -> str:
    """The envelope's `detail` holds at most 300 characters (genoarch_schema.Abstention). The full text stays in the output; here the first sentences
    that fit are kept
    and the research-use-only sentence always ends the text."""
    notice = "Research use only; not a treatment recommendation."
    if len(message) <= limit:
        return message
    body = message[: -len(notice)].rstrip() if message.endswith(notice) else message
    room = limit - len(notice) - 1
    kept = ""
    for sentence in body.split(". "):
        piece = sentence if sentence.endswith(".") else sentence + "."
        candidate = (kept + " " + piece).strip()
        if len(candidate) > room:
            break
        kept = candidate
    if not kept:
        kept = body[: room - 3].rstrip() + "..."
    return f"{kept} {notice}"


def downstream_plan(output: Mapping[str, Any], run_ref: str = "SYNTH-RUN-0000") -> dict[str, Any]:
    """Stage statuses after Step 9 for one target, using the platform's status names (SUCCEEDED, ABSTAINED, SKIPPED, READY)."""
    abstained = output["decision"] == "abstain"
    s09: dict[str, Any] = {"stage": "S09", "status": "ABSTAINED" if abstained else "SUCCEEDED"}
    if abstained:
        codes = [a["code"] for a in output["abstentions"]]
        s09["reasons"] = codes
        if any(c in VALIDITY_CODES for c in codes):
            gate = output.get("validity_gate", {}).get("gate", "hold")
            s09["hold"] = {"by": "9d", "gate": gate}
    skipped = {"status": "SKIPPED", "reason": "upstream_abstained"}
    ready = {"status": "READY", "reason": "direction_conditioned"}
    return {
        "run_ref": run_ref,
        "case_id": output["case_id"],
        "stages": [
            s09,
            {"stage": "S10", "status": "READY", "note": "gene-level only"},
            {"stage": "S11", **(skipped if abstained else ready)},
            {"stage": "S12", **(skipped if abstained else ready)},
        ],
    }


def record_provenance(log: ProvenanceLog, assessment: TargetAssessment, *, run_id: str, started_at: str, finished_at: str) -> list[dict[str, Any]]:
    """Append the stage events for one target and return them. `started_at` and `finished_at` are UTC times the caller read from its own clock."""
    output = assessment.output
    used = [{"name": r["name"], "version": r["version"], "licence_class": r["licence_class"]} for r in output["resources"]]
    events = [log.append("stage_started", run_id=run_id, at=started_at, stage=STAGE_NAME, activity=f"stage:{STAGE_NAME}@{__version__}", used=used)]
    digest = output_digest(output)
    if output["decision"] == "abstain":
        a = output["abstentions"][0]
        events.append(
            log.append(
                "stage_abstained", run_id=run_id, at=finished_at, stage=STAGE_NAME, output_hash=digest, detail={"code": a["code"], "reason": a["reason"]}
            )
        )
    else:
        events.append(
            log.append(
                "stage_succeeded",
                run_id=run_id,
                at=finished_at,
                stage=STAGE_NAME,
                output_hash=digest,
                detail={"decision": output["decision"], "direction": output["direction"]},
            )
        )
    return events


def to_stage_result(assessment: TargetAssessment, stage_input: Any, *, pins: tuple[PinRef, ...] = ()) -> StageResult:
    """The platform envelope: an abstention carries `resolves_with` tokens only; a payload carries the whole output."""
    output = assessment.output
    if output["decision"] != "abstain":
        return make_stage_result(STAGE_NAME, __version__, stage_input, DeterminismClass.EXACT, payload=dict(output), provenance=pins)
    a = output["abstentions"][0]
    abstention = Abstention(
        reason=AbstentionReason(a["reason"]),
        detail=short_detail(a["message"]),
        code=a["code"],
        resolves_with=[ResolveWith(action=r["action"]) for r in a["resolves_with"]],
    )
    return make_stage_result(STAGE_NAME, __version__, stage_input, DeterminismClass.EXACT, abstention=abstention, provenance=pins)
