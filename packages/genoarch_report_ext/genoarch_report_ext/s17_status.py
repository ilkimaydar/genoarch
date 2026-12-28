"""S17-3: the hand-off of the composed status to S08 and S09 (S17 section 4.2; owner decision D-S17-2, default: S17 composes, downgrade only).

The rule itself (`monotone_downgrade_v1`) is built in `genoarch_report` and is not repeated here. What was pending is the hand-off: the status goes
to S08 and S09
as a word. It carries no number and no guarantee, so S09 gets `diagnosis_confidence: None` (S17 section 4.2 says S09 would read a number as one), and
S08, which reads
S05 only, gets the statement of the gap when the composed status is below S05's. S08's status words other than `ANSWERED` are not in the files read:
a word outside the
small table below leaves the ceiling unknown and says so (UNVERIFIED). The check never raises a status. The options "none" and "S08 re-evaluates" are not built.
Research use only.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Optional

from genoarch_report.compose import STATUS_RANK

from .decisions import Settings, assumed, default_settings, require_built
from .errors import ExtRefused

S08_CEILING = {"ANSWERED": "answered"}  # the only S08 status word in the files read; others leave the ceiling unknown
GAP_TEXT = "S08 reads the reconciliation stage only, so its routing status can be higher than the composed status of this report."


def status_handoff(report: Mapping[str, Any], *, settings: Optional[Settings] = None) -> dict[str, Any]:
    """The word-only view for S08 and S09. Refuses (`REPORT_SHAPE`) a report without a verdict and (`STATUS_RAISED`) a status above the S05 ceiling."""
    s = settings or default_settings()
    require_built(s, "s17_status_composer")
    verdict = report.get("verdict") if isinstance(report, Mapping) else None
    if not isinstance(verdict, Mapping) or verdict.get("status") not in STATUS_RANK:
        raise ExtRefused("REPORT_SHAPE")
    status = verdict["status"]
    ceiling = S08_CEILING.get(str(verdict.get("s08_routing_status")))
    if ceiling is not None and STATUS_RANK[status] > STATUS_RANK[ceiling]:
        raise ExtRefused("STATUS_RAISED")
    gap = ceiling is not None and STATUS_RANK[status] < STATUS_RANK[ceiling]
    return {
        "schema": "udp.report_ext.s17_status_handoff/1",
        "research_use_only": True,
        "status": status,
        "rule": verdict.get("rule"),
        "ceiling_known": ceiling is not None,
        "composed_guarantee": "none_claimed",
        "downgraded_by": verdict.get("downgraded_by"),
        "s08": {"routing_status": verdict.get("s08_routing_status"), "gap_listed": gap, "gap_text": GAP_TEXT if gap else None},
        "s09": {"status_word": status, "diagnosis_confidence": None, "number": None},
        "default_assumed": assumed(s, "D-S17-2"),
    }


__all__ = ["GAP_TEXT", "S08_CEILING", "status_handoff"]
