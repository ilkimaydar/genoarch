"""Worked example runner: `python -m genoarch_handoff_target <input.json>` prints one JSON report, the same bytes on every run.

The input is the worked-example format (see README.md): a top-level `synthetic_notice`, a case id, a case date, a run id and a list of S09 outputs
as S09 wrote them. The command refuses an input without the notice: it is a demonstration of the hand-offs on synthetic data; a real case goes through
the Python functions, never through this file. It reads one file and opens no connection.
"""

from __future__ import annotations

import json
import sys
from datetime import date
from typing import Any, Mapping, Optional, Sequence

from .errors import HandoffRefused, refuse
from .gate import chain_inputs, s11_gate, s14_subject, s21_decision
from .s09_s18 import bind_s09
from .settings import Settings
from .stubs import not_built_envelope
from .vocab import NOT_BUILT_STAGES

NOTICE = "SYNTHETIC, not a real person"


def _row(out: Mapping[str, Any], run_id: str, settings: Settings) -> dict[str, Any]:
    echo = out.get("target") or {}
    refusal = s11_gate(out)
    binding = bind_s09(out, run_id=run_id, settings=settings)
    chain = chain_inputs(out)
    return {
        "gene": (echo.get("gene") or {}).get("symbol"),
        "disease": (echo.get("disease") or {}).get("id"),
        "s09": {"decision": out.get("decision"), "direction": out.get("direction")},
        "s11": "runs" if refusal is None else {"skipped_with": refusal.code, "rows": list(refusal.rows)},
        "s14_direction": s14_subject(out).direction,
        "s18": {"target_id": binding.target_id, "run_digest": binding.run_digest, "source_digest": binding.source_digest},
        "s21_decision": s21_decision(out).decision,
        "undeclared_edges": [list(edge) for edge in chain.undeclared_edges],
    }


def build_report(document: Mapping[str, Any], settings: Optional[Settings] = None) -> dict[str, Any]:
    """The report for one worked-example input. Raises `HandoffRefused` for a bad input."""
    settings = settings or Settings()
    if document.get("synthetic_notice") != NOTICE:
        raise refuse("HO_BAD_SHAPE", "the input has no synthetic_notice; the command runs the synthetic worked example only")
    case_date = date.fromisoformat(document["case_date"])
    stubs = {stage: not_built_envelope(stage, case_date, settings) for stage in NOT_BUILT_STAGES}
    return {
        "synthetic_notice": NOTICE,
        "case_id": document["case_id"],
        "targets": [_row(out, document["run_id"], settings) for out in document["s09_outputs"]],
        "stubs": {stage: {"status": env.status, "version": env.stage_version, "code": env.abstentions[0]["code"]} for stage, env in stubs.items()},
        "default_assumed": settings.labels("stub_status", "target_id_separator"),
        "scope": "Research use only. Hand-off conversion; no stage was re-run and nothing here is a result about a person.",
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 1:
        print("usage: python -m genoarch_handoff_target <worked-example-input.json>", file=sys.stderr)
        return 2
    with open(args[0], encoding="utf-8") as handle:
        document = json.load(handle)
    try:
        report = build_report(document)
    except HandoffRefused as exc:
        print(json.dumps({"refused": exc.refusal.code, "detail": exc.refusal.detail}, sort_keys=True), file=sys.stderr)
        return 1
    sys.stdout.write(json.dumps(report, indent=1, sort_keys=True, ensure_ascii=True) + "\n")
    return 0
