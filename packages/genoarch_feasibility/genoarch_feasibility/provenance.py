"""Provenance events for a run of Step 18, written through `genoarch_prov` (composed by import; nothing is copied from it).

One event per note, in request order. The event kind follows the block status (SUCCEEDED, ABSTAINED, SKIPPED, FAILED to the matching `stage_*` kind of the
A10 and SF6 lists). A REFUSED note has block status ABSTAINED (S18 conflict table, SF2 and SF6 row: "map REFUSED to Block status ABSTAINED", a pick), so it is
written as `stage_abstained` and its `detail` names the S18 audit action (`scope_guard.deny` or `lint.refuse`), which SF2 has not registered yet.
`detail` holds metadata only: the screen state, the target id and one code. The output hash is the note's digest. The caller supplies `run_id` and `at`;
no clock is read here. Research use only.
"""

from __future__ import annotations

from typing import Any

from genoarch_prov import ProvenanceLog

from .engine import note_digest
from .models import AuditEvent, Note, RunResult

STAGE_NAME = "gene_directed_note"  # the Dossier key named in the S18 conflict table (S15 and S22 row); the platform's stage registry name is UNVERIFIED
_KIND = {"SUCCEEDED": "stage_succeeded", "ABSTAINED": "stage_abstained", "SKIPPED": "stage_skipped", "FAILED": "stage_failed"}


def event_detail(note: Note, audit: dict[str, AuditEvent]) -> dict[str, Any]:
    """Metadata for one note: its screen state and target id, plus the one code that explains a non-success (no record text, no gene, no disease)."""
    detail: dict[str, Any] = {"screen_state": note.screen_state, "target_id": note.target_id}
    if note.refusal is not None:
        detail["code"] = note.refusal.code
        detail["rule_id"] = note.refusal.rule_id
        if note.target_id in audit:
            detail["audit_action"] = audit[note.target_id].action
    elif note.abstentions:
        detail["code"] = note.abstentions[0].code
    elif note.upstream is not None:
        detail["code"] = note.upstream.code
    return detail


def append_run(log: ProvenanceLog, result: RunResult, *, run_id: str, at: str) -> list[dict[str, Any]]:
    """Append one stage event per note to `log` and return the events as written."""
    audit = {event.target_id: event for event in result.audit_events}
    written = []
    for note in result.notes:
        written.append(
            log.append(
                _KIND[note.status],
                run_id=run_id,
                at=at,
                stage=STAGE_NAME,
                activity="stage:gene_directed_note@0.1.0",
                output_hash=note_digest(note),
                detail=event_detail(note, audit),
            )  # fmt: skip
        )
    return written
