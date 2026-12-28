"""The worked example: one SYNTHETIC case through the S06 and S07 pieces of this package.

SYNTHETIC, not a real person. The function below is a pure function of the case file and the replay fixtures: it reads no clock, makes no network call and
uses no random source, so two runs give the same bytes. Research use only; every value it prints is invented.
"""

from __future__ import annotations

import dataclasses
import json
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from genoarch_connectors.client import fetch
from genoarch_connectors.transports import ReplayTransport
from genoarch_mechanism import CalibrationTables
from genoarch_mechanism.models import AbstentionOut, PhenotypeIn
from genoarch_mechanism.reference import ReferenceBundle, load_json
from genoarch_mechanism.registry import MODULES
from genoarch_omics import Candidate, Reference, S07Input, parse_model, run_s07
from pydantic import BaseModel

from .defaults import ASSUMED, DEFAULT_ASSUMED, RUO_NOTICE, SYNTHETIC_NOTICE
from .s06_abstain import envelopes
from .s06_affected import MappingTables, map_phenotype, review_summary
from .s06_expression import CellGuideMarkers, GtexRequestScope, VersionedIdMap, cellguide_pin, marker_membership, tissue_specificity_tau
from .s06_registry import SPEC_STATUS, GtexDateRecord, attribution_for, effective_licence, gate_module, resolve_pin_ext, taint_decision
from .s06_splicing import ManeTranscript, PrecomputedSplice, SpliceVaultTable, run_splicing
from .s07_metabolite import ExpectationTable, Feature, build_metabolite_lane, non_rna_reference
from .s07_prep import prepare, verify_preregistration
from .s07_privacy import privacy_report
from .s07_protein import ProteinInput, build_protein_lane, lane_summary
from .s07_registry import REGISTRY, ResourceRefused, check_reference, registry_class

CLOCK_DAY = datetime(2026, 12, 25, 12, 0, 0, tzinfo=timezone.utc)
ALL_DECISIONS = ("OD-001", "OD-002", "OD-003", "OD-004", "OD-005", "OD-006", "OD-011", "OD-017", "OD-028", "OD-031", "OD-054", "OD-055")


def _plain(node: Any) -> Any:
    """Plain JSON data for a dataclass, a pydantic model, a tuple or a nest of them."""
    if isinstance(node, BaseModel):
        return node.model_dump(mode="json")
    if dataclasses.is_dataclass(node) and not isinstance(node, type):
        return {f.name: _plain(getattr(node, f.name)) for f in dataclasses.fields(node)}
    if isinstance(node, dict):
        return {str(k): _plain(v) for k, v in node.items()}
    if isinstance(node, (list, tuple)):
        return [_plain(v) for v in node]
    if isinstance(node, date):
        return node.isoformat()
    return node


def render(data: dict[str, Any]) -> str:
    """The golden-file form: sorted keys, two-space indent, ASCII only, one trailing newline."""
    return json.dumps(data, indent=2, sort_keys=True) + "\n"


def read_example_json(path: Path) -> dict[str, Any]:
    """A reference file of the example: IMP28's loader drops `_label`; the notice field is checked and removed here, since the models forbid extra fields."""
    data = load_json(path)
    if data.pop("synthetic_notice", None) != SYNTHETIC_NOTICE:
        raise ValueError("an example reference file must carry the SYNTHETIC notice")
    return data


def _s06(case: dict[str, Any], base: Path) -> dict[str, Any]:
    s = case["s06"]
    as_of = date.fromisoformat(case["knowledge_asof"])
    bundle = ReferenceBundle.model_validate(read_example_json(base / "reference" / "ext_reference.synthetic.json"))
    tables = CalibrationTables.model_validate(read_example_json(base / "reference" / "ext_calibration.synthetic.json"))
    transport = ReplayTransport.from_directory(base / "fixtures")
    profile = s["operator_profile"]
    gene = s["gene"]["symbol"]
    gates = {}
    for module in sorted(MODULES):
        licence = effective_licence(module)
        blocks = {name: gate_module(module, name) for name in ("commercial", "non_commercial_org")}
        gates[module] = {
            "spec_status": SPEC_STATUS.get(module),
            "class": licence.licence_class,
            "class_source": licence.class_source,
            "blocked": {name: (block.reason if block else None) for name, block in blocks.items()},
        }
    pin, pin_block = resolve_pin_ext("gtex", as_of, bundle.pins, [GtexDateRecord.model_validate(s["gtex_date_record"])])
    taint = taint_decision(["hpa", "string"], include_share_alike=True)
    attribution = attribution_for(["hpa", "string"], bundle.attribution)
    mapped = map_phenotype(PhenotypeIn.model_validate(s["phenotype"]), None, bundle, MappingTables.model_validate(s["mapping"]))
    snapshot, snapshot_block = cellguide_pin(as_of, s["cellguide"]["pins"])
    markers = {cl: fetch(CellGuideMarkers(), transport, clock=lambda: CLOCK_DAY, snapshot=snapshot, cl_id=cl) for cl in mapped.affected.cell_types}
    evidence = marker_membership(gene, markers)
    mapping = VersionedIdMap(bundle.gencode_ids).map(s["gene"]["ensg"], s["gtex_dataset"])
    with GtexRequestScope(transport, lambda: CLOCK_DAY) as scope:
        rows = scope.median(mapping.versioned or "", s["gtex_dataset"])
        tau = tissue_specificity_tau(rows.values())
        storable = scope.storable(derived_llr=0.7)
    try:
        scope.rows
        closed = False
    except RuntimeError:
        closed = True
    sp = s["splicing"]
    mane = {k: ManeTranscript.model_validate(v) for k, v in sp["mane"].items()}
    vault = SpliceVaultTable.model_validate(sp["vault"])
    splice = []
    for item in sp["variants"]:
        pre = {k: PrecomputedSplice.model_validate(v) for k, v in item["precomputed"].items()}
        result = run_splicing(item["key"], gene, item["consequence"], mane=mane, precomputed=pre, vault=vault, tables=tables, case_profile=profile)
        splice.append(_plain(result))
    outs = [AbstentionOut.model_validate(a) for a in s["abstentions"]]
    return {
        "registry": {
            "modules": gates,
            "gtex_pin": _plain(pin),
            "gtex_pin_block": _plain(pin_block),
            "taint": _plain(taint),
            "attribution": _plain(attribution),
        },
        "affected": _plain(review_summary(mapped)),
        "cellguide": {"snapshot": snapshot, "snapshot_block": snapshot_block, "cell_types": sorted(markers), "membership": _plain(evidence)},
        "gtex": {"mapping": _plain(mapping), "tau": None if tau is None else round(tau, 4), "rows_closed_after_scope": closed, "storable": _plain(storable)},
        "splicing": splice,
        "abstentions": [
            {
                "code": e.code,
                "kind": "denial" if e.denial else "abstention",
                "reason": e.abstention.reason.value if e.abstention else e.denial.code,  # type: ignore[union-attr]
                "detail": (e.abstention.detail if e.abstention else e.denial.detail),  # type: ignore[union-attr]
                "truncated": e.truncated,
                "wording_status": e.wording_status,
            }
            for e in envelopes(outs)
        ],
    }


def _s07(case: dict[str, Any]) -> dict[str, Any]:
    s7 = case["s07"]
    local = json.loads(json.dumps(s7["local"]))  # a copy: the case file's record is not changed
    candidates = [Candidate.model_validate(c) for c in local["candidates"]]
    protein_lane, protein_report = build_protein_lane(ProteinInput.model_validate(s7["protein"]))
    met = s7["metabolite"]
    metabolite_lane, metabolite_report = build_metabolite_lane(
        candidates,
        [Feature.model_validate(f) for f in met["features"]],
        ExpectationTable.model_validate(met["expectations"]),
        Reference.model_validate(met["reference"]),
        met["pipeline"],
        met["qc"],
    )
    for lane in (protein_lane, metabolite_lane):
        if lane is not None:
            local["lanes"].append(lane.model_dump(mode="json"))
    prepared = prepare(local)
    problems = verify_preregistration(prepared.manifest, prepared.bundle)
    output = run_s07(parse_model(S07Input, prepared.bundle))
    checks = []
    for row in s7["reference_checks"]:
        reference = non_rna_reference(row["kind"], 60, "SYNTHETIC", row["claimed_class"], "synthetic_tissue")
        try:
            decision = check_reference(row["resource"], reference, as_of=date.fromisoformat(case["knowledge_asof"]))
            checks.append(
                {
                    "resource": row["resource"],
                    "registry_class": registry_class(row["resource"]).licence_class,
                    "outcome": "accepted",
                    "decision": _plain(decision),
                }
            )
        except ResourceRefused as exc:
            checks.append(
                {"resource": row["resource"], "registry_class": registry_class(row["resource"]).licence_class, "outcome": "refused", "code": exc.code}
            )
    return {
        "prep": {"manifest": prepared.manifest, "preregistration_problems": problems},
        "protein": _plain(lane_summary(protein_lane, protein_report)),
        "metabolite": {
            "built": metabolite_lane is not None,
            "calls": _plain(metabolite_report.calls),
            "pathways": metabolite_report.pathways,
            "skipped": [list(item) for item in metabolite_report.skipped],
            "default_assumed": [dict(label) for label in metabolite_report.labels],
        },
        "engine": {
            "verdict": output.verdict,
            "k_tests": output.k_tests,
            "candidates": [
                {
                    "id": c.id,
                    "gene": c.gene_symbol,
                    "mechanism": c.mechanism,
                    "prior": c.prior,
                    "lr": c.lr,
                    "posterior": c.posterior,
                    "label": c.label,
                    "rank": [c.prior_rank, c.posterior_rank],
                    "lanes": [{"lane": v.lane, "outcome": v.outcome, "lr": v.lr, "label": v.label, "code": v.code} for v in c.lanes],
                }
                for c in output.candidates
            ],
            "abstentions": [{"reason": a.reason, "code": a.code} for a in output.abstentions],
            "output_hash": output.output_hash(),
        },
        "reference_checks": checks,
        "privacy": _plain(privacy_report(prepared.bundle)),
        "registry_size": len(REGISTRY),
    }


def run_example(case_path: Path, base: Path) -> dict[str, Any]:
    """Run the worked example. `case_path` is the case file and `base` the examples folder that holds `reference/` and `fixtures/`."""
    case = json.loads(Path(case_path).read_text(encoding="utf-8"))
    return {
        "synthetic_notice": SYNTHETIC_NOTICE,
        "research_use_only": RUO_NOTICE,
        "case_id": case["case_id"],
        "knowledge_asof": case["knowledge_asof"],
        "label_vocabulary": DEFAULT_ASSUMED,
        "default_assumed": [dict(label) for label in ASSUMED.labels(*ALL_DECISIONS)],
        "s06": _s06(case, Path(base)),
        "s07": _s07(case),
    }
