"""Audit events for the translation step, written through ``genoarch_prov.ProvenanceLog`` (S15 section 4.10, SB12 section 4.1).

A refusal becomes a ``stage_denied`` event whose detail holds the refusal code, the rule id and the pointer only: the message text is never copied, so an
event cannot carry a case value. A block status maps to the event kind of the same name. An assembled dossier becomes ``report_emitted`` with its content
digest. ``genoarch_prov`` takes lower-case stage ids, so ``S15b`` is written ``s15b``. The mapping of a refusal to ``stage_denied`` is a decision for
the integration step (the provenance vocabulary has no kind named for a refused dossier).
"""

from __future__ import annotations

from typing import Any, Dict, Mapping, Union

from genoarch_prov import ProvenanceLog, sensitive_paths

from .assemble import DossierRefused
from .checks import Refusal
from .dossier import Dossier

BLOCK_EVENT_KIND = {"SUCCEEDED": "stage_succeeded", "ABSTAINED": "stage_abstained", "SKIPPED": "stage_skipped", "FAILED": "stage_failed"}


def _stage(stage: str) -> str:
    return stage.lower()


def log_refusal(log: ProvenanceLog, refusal: Union[Refusal, DossierRefused], *, run_id: str, at: str) -> Dict[str, Any]:
    """One ``stage_denied`` event for a refusal: code, rule id and pointer. The pointer is checked for anything shaped like an address or credential."""
    detail = {"code": refusal.code, "rule_id": refusal.rule, "pointer": refusal.pointer}
    if sensitive_paths(detail):
        detail["pointer"] = "WITHHELD"
    return log.append("stage_denied", run_id=run_id, at=at, stage="s15", activity="assemble_dossier", detail=detail)


def log_block(log: ProvenanceLog, block: Mapping[str, Any], *, run_id: str, at: str) -> Dict[str, Any]:
    """One event for a block of 15b to 15g, by its status. The detail names the status and the number of abstentions, never their text."""
    detail = {"status": block["status"], "n_abstentions": len(block["abstentions"]), "n_unverified": len(block["unverified"])}
    return log.append(BLOCK_EVENT_KIND[block["status"]], run_id=run_id, at=at, stage=_stage(block["stage"]), activity="build_block", detail=detail)


def log_dossier(log: ProvenanceLog, dossier: Dossier, *, run_id: str, at: str) -> Dict[str, Any]:
    """The ``report_emitted`` event of an assembled dossier, with its content digest as the output hash."""
    digest_hex = dossier.header.content_sha256.split(":", 1)[1]
    return log.append(
        "report_emitted",
        run_id=run_id,
        at=at,
        stage="s15",
        activity="assemble_dossier",
        output_hash=digest_hex,
        detail={"dossier_id": dossier.header.dossier_id, "n_ledger_entries": len(dossier.abstention_ledger)},
    )


__all__ = ["BLOCK_EVENT_KIND", "log_refusal", "log_block", "log_dossier"]
