"""Step 1 leftovers on top of genoarch_phenotyping (IMP53, specification S01): provenance stamping (S01-03), the input side of 1b (S01-05),
marginalisation and a latency benchmark (S01-12), the selection export to L1 and L4 (S01-14), the as-of evaluation harness (S01-15) and the
abstention report by annotation depth (S01-17).

Research use only. Nothing here is a diagnosis, and no ranking accuracy is claimed: when it is mentioned, the strict pair stands beside the headline
(disease top-1 0.232 with the case's own paper withheld, E0b, provisional AI-agent run, against 0.613 with it in the index).
"""
from ._version import STAGE_VERSION, __version__
from .asof_eval import AsOfReport, AsOfRow, CaseOutcome, EvalCase, PublishPolicy, evaluate_as_of, snapshot_for
from .bench import LatencyReport, time_calls
from .depth_report import DepthRecord, annotation_depth, depth_report, source_of, tertile_cuts, tertile_of
from .export import SelectionExport, export_selection, next_evidence_items, risk_ledger_row, to_step1_evidence
from .inputs import confidence_tables, findings_for_case, findings_from_hpo_terms, gate_view_of_text
from .marginalise import EngineRanker, Marginalised, draw_seed, marginalise
from .models import (
    Consent,
    HpoTermInput,
    Provenance,
    RunExtras,
    S01Config,
    S01Input,
    S01Output,
    S1cResult,
)
from .provenance import (
    AsOfViolationError,
    ProvenanceError,
    ReleaseInfo,
    build_provenance,
    check_index_asof,
    file_sha256,
    record_run,
    release_tag,
    releases_behind,
    stage_event_calls,
)
from .step1 import Step1Run, build_s1c, run_step1

__all__ = [
    "AsOfReport", "AsOfRow", "AsOfViolationError", "CaseOutcome", "Consent", "DepthRecord", "EngineRanker", "EvalCase", "HpoTermInput", "LatencyReport",
    "Marginalised", "Provenance", "ProvenanceError", "PublishPolicy", "ReleaseInfo", "RunExtras", "S01Config", "S01Input", "S01Output", "S1cResult",
    "STAGE_VERSION", "SelectionExport", "Step1Run", "__version__", "annotation_depth", "build_provenance", "build_s1c", "check_index_asof",
    "confidence_tables", "depth_report", "draw_seed", "evaluate_as_of", "export_selection", "file_sha256", "findings_for_case", "findings_from_hpo_terms",
    "gate_view_of_text", "marginalise", "next_evidence_items", "record_run", "release_tag", "releases_behind", "risk_ledger_row", "run_step1",
    "snapshot_for", "source_of", "stage_event_calls", "tertile_cuts", "tertile_of", "time_calls", "to_step1_evidence",
]
