"""Stage registration for the workflow engine: S05 `reconcile` and the sub-steps 5a, 5b and 6a as `genoarch_dag` stages, so that a run writes its events
to a `genoarch_prov` log. Both packages are imported, neither is edited.

Stage ids and their artifact names are this package's picks (UNVERIFIED): S05 section 2 names `reconcile` (t1_cpu, cost 0) but the dag placement list has
`t1_api`, not `t1_cpu`; SB5 section 7 and the conflicts list say A10 still needs ids for 5a, 5b and 6a. 5a, 5b and 6a run in the browser in the spec
(SB5 section 9), so they are placed `t0_client` here. The dag abstention carries no payload, so a declined S05 gate ends ABSTAINED here without the
full output; call `reconcile` directly to get the ranked list (decision for the integration step).
"""
from __future__ import annotations

from typing import Any

from genoarch_dag import Placement, StageContext, StageRegistry, StageResult

from ._base import dump
from ._version import __version__
from .assay import run_6a
from .models_s05 import CalibrationCertificate, S05Input, S05Resources
from .models_sb5 import S5aInput, S5bInput, S6aInput
from .nextbest import rank_candidates
from .ontology import OntologyView
from .reconcile import reconcile
from .reverse import build_checklist

STAGE_IDS = {"reconcile": "reconcile", "5a": "reverse_phenotype", "5b": "next_best_test", "6a": "assay_intake"}


def build_registry() -> StageRegistry:
    """A fresh registry with the four stages. Inputs arrive as plain JSON artifacts: `s05_case` (`input`, optional `resources` and `certificate`),
    `s5a_case` (`input`, `hpo_slice`), `s5b_input` and `s6a_input`."""
    reg = StageRegistry()

    @reg.stage(STAGE_IDS["reconcile"], __version__, requires=["s05_case"], produces=["s05_output"], determinism_class="exact", placement=Placement.T1_API,
               estimated_credits=0, unit="case")
    def _reconcile(ctx: StageContext) -> StageResult:
        case = ctx.inputs["s05_case"]
        cert = CalibrationCertificate(**case["certificate"]) if case.get("certificate") else None
        result = reconcile(S05Input(**case["input"]), S05Resources(**(case.get("resources") or {})), cert)
        if result.output.gate.answered:
            return StageResult.ok({"s05_output": dump(result)}, credits_used=0)
        reason = (result.abstention or {}).get("reason", "upstream_abstained")
        return StageResult.abstain(reason, detail=result.message or "", next_action="see next_evidence in the S05 output", credits_used=0)

    @reg.stage(STAGE_IDS["5a"], __version__, requires=["s5a_case"], produces=["s5a_output"], determinism_class="exact", placement=Placement.T0_CLIENT,
               estimated_credits=0, unit="hypothesis")
    def _reverse(ctx: StageContext) -> StageResult:
        case = ctx.inputs["s5a_case"]
        out = build_checklist(S5aInput(**case["input"]), OntologyView.from_slice(case["hpo_slice"]))
        if out.abstained:
            return StageResult.abstain("input_out_of_domain", detail=out.message or "", next_action="enter features from a published case series",
                                       credits_used=0)
        return StageResult.ok({"s5a_output": dump(out)}, credits_used=0)

    @reg.stage(STAGE_IDS["5b"], __version__, requires=["s5b_input"], produces=["s5b_output"], determinism_class="exact", placement=Placement.T0_CLIENT,
               estimated_credits=0, unit="case")
    def _next_best(ctx: StageContext) -> StageResult:
        out = rank_candidates(S5bInput(**ctx.inputs["s5b_input"]))
        if out.abstained:
            return StageResult.abstain("no_evidence_found", detail=out.message or "", next_action="reanalysis after new knowledge", credits_used=0)
        return StageResult.ok({"s5b_output": dump(out)}, credits_used=0)

    @reg.stage(STAGE_IDS["6a"], __version__, requires=["s6a_input"], produces=["s6a_output"], determinism_class="exact", placement=Placement.T0_CLIENT,
               estimated_credits=0, unit="case")
    def _assay(ctx: StageContext) -> StageResult:
        return StageResult.ok({"s6a_output": dump(run_6a(S6aInput(**ctx.inputs["s6a_input"])))}, credits_used=0)

    return reg


def stage_outputs(record: dict[str, Any], stage: str, blobs: Any) -> dict[str, Any]:
    """The outputs a finished run record holds for one stage, read from the blob store by the stage's `output_hash` (empty unless the stage SUCCEEDED).
    A stage that ABSTAINED has its abstention under that hash instead; read it from `blobs` directly."""
    for run in record["stage_runs"]:
        if run["stage"] == stage and run.get("status") == "SUCCEEDED" and run.get("output_hash"):
            return dict(blobs.get(run["output_hash"]))
    return {}
