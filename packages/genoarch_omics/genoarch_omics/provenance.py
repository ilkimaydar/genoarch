"""Provenance events for one S07 run, written through `genoarch_prov` (S07 backlog task 14; research use only).

The log is injected, and so are the run id and both times: this module reads no clock and generates no id, so the same call writes the same bytes.
An ABSTAINED run is a success, not a failure (S07 section 7), so it is logged with `stage_abstained`; a run with no omics data is `stage_skipped`.
"""

from __future__ import annotations

from typing import Any, Optional

from genoarch_prov import ProvenanceLog

from ._version import __version__
from .outputs import S07Output

STAGE_NAME = "multi_omics_corroboration"  # UNVERIFIED: A10 names no stage for Step 7; the name is this package's pick (pattern [a-z][a-z0-9_]*)
_TERMINAL = {"complete": "stage_succeeded", "partial": "stage_succeeded", "abstained": "stage_abstained", "skipped": "stage_skipped"}


def emit_provenance(
    log: ProvenanceLog, output: S07Output, *, run_id: str, started_at: str, finished_at: str, params_hash: Optional[str] = None
) -> list[dict[str, Any]]:
    """Append `stage_started` and one terminal event for the run and return both. `at` strings are `YYYY-MM-DDTHH:MM:SS[.f]Z`."""
    agent = {"software": "genoarch_omics", "version": __version__}
    started = log.append("stage_started", run_id=run_id, at=started_at, stage=STAGE_NAME, agent=agent, params_hash=params_hash)
    detail = {
        "verdict": output.verdict,
        "k_tests": output.k_tests,
        "calibration_version": output.calibration_version,
        "abstention_codes": sorted({item.code for item in output.abstentions}),
        "pins": list(output.pins),
        "research_use_only": True,
    }
    finished = log.append(
        _TERMINAL[output.verdict],
        run_id=run_id,
        at=finished_at,
        stage=STAGE_NAME,
        agent=agent,
        params_hash=params_hash,
        output_hash=output.output_hash(),
        detail=detail,
    )
    return [started, finished]
