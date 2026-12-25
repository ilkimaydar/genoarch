"""Refusal events for the append-only provenance log (SB7 section 8, V04 SG-3: one refusal event, no free text, per ABSTAINED or DENIED output).

The log itself is `genoarch_prov.ProvenanceLog`; this module only builds the arguments of one event and appends it when asked. The event carries closed
tokens (the reason, the `resolves_with` token) and the output hash, never the human-readable message and never a case identifier. The timestamp and the
run id are passed in: nothing here reads a clock.
"""

from __future__ import annotations

from typing import Any, Dict, Mapping, Optional

from genoarch_prov import ProvenanceLog

from .common import RoutingError

STAGE = "unsolved_case_routing"  # IMP29 name; the stage name pattern is [a-z][a-z0-9_]{0,62} (genoarch_prov)
KIND_FOR_STATUS = {"ABSTAINED": "stage_abstained", "DENIED": "stage_denied"}


def refusal_event(output: Mapping[str, Any], *, run_id: str, at: str) -> Optional[Dict[str, Any]]:
    """The arguments of one `ProvenanceLog.append` call for an ABSTAINED or DENIED output; None for any other status (no event for an answer)."""
    status = output.get("status")
    if status not in KIND_FOR_STATUS:
        return None
    abstention = output.get("abstention")
    digest = str(output.get("output_hash", ""))
    if not abstention or not digest.startswith("sha256:"):
        raise RoutingError("a refused output needs an abstention and a sealed output hash")
    return {
        "kind": KIND_FOR_STATUS[status],
        "run_id": run_id,
        "at": at,
        "stage": STAGE,
        "output_hash": digest[len("sha256:") :],
        "detail": {"reason": abstention["reason"], "resolves_with": abstention.get("resolves_with")},
    }


def log_refusal(log: ProvenanceLog, output: Mapping[str, Any], *, run_id: str, at: str) -> Optional[Dict[str, Any]]:
    """Append the refusal event of an output to the log and return the stored event, or return None when the output was not a refusal."""
    args = refusal_event(output, run_id=run_id, at=at)
    if args is None:
        return None
    return log.append(args["kind"], run_id=args["run_id"], at=args["at"], stage=args["stage"], output_hash=args["output_hash"], detail=args["detail"])
