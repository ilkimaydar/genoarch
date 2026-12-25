"""genoarch_feasibility: Step 18, a feasibility note for gene-directed approaches (research use only).

The note copies the six states of the target assessment table (Step 9) for each target, lists the public evidence that bears on each row with its
source, version and date, and owns no verdict: it ranks, scores and recommends nothing and designs no construct, guide, oligonucleotide or compound.
It does not run when Step 9 abstains. Everything here is deterministic, offline and synthetic-data only. See the package README.
"""

from __future__ import annotations

from ._version import __version__
from .checks import CHECKS, Finding, check_note
from .documents import RegulatoryRow, RegulatoryTable, document_pointers
from .engine import binding_problem, build_note, dump, note_digest, refusal_note, run
from .lint import forbidden_keys, lint, lint_obj, normalize
from .models import (
    AuditEvent,
    EvidenceRow,
    GeneFacts,
    Note,
    PersonLabel,
    RequestRejected,
    Row,
    RunResult,
    S18Request,
    Target,
    parse_request,
)
from .precedent import (
    PrecedentFixture,
    PrecedentSource,
    PubmedRecord,
    PubmedResult,
    RegistryRecord,
    RegistryResult,
    ReplayPrecedentSource,
    SourceError,
    build_ladder,
    classify,
)
from .provenance import append_run
from .render import render_json, render_markdown, render_run_json
from .s09_shim import S09Block, S09ShapeError, digest_of_raw, row_states

__all__ = [
    "CHECKS",
    "AuditEvent",
    "EvidenceRow",
    "Finding",
    "GeneFacts",
    "Note",
    "PersonLabel",
    "PrecedentFixture",
    "PrecedentSource",
    "PubmedRecord",
    "PubmedResult",
    "RegistryRecord",
    "RegistryResult",
    "RegulatoryRow",
    "RegulatoryTable",
    "ReplayPrecedentSource",
    "RequestRejected",
    "Row",
    "RunResult",
    "S09Block",
    "S09ShapeError",
    "S18Request",
    "SourceError",
    "Target",
    "__version__",
    "append_run",
    "binding_problem",
    "build_ladder",
    "build_note",
    "check_note",
    "classify",
    "digest_of_raw",
    "document_pointers",
    "dump",
    "forbidden_keys",
    "lint",
    "lint_obj",
    "normalize",
    "note_digest",
    "parse_request",
    "refusal_note",
    "render_json",
    "render_markdown",
    "render_run_json",
    "row_states",
    "run",
]
