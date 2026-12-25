"""SF5 4.5 run manifest: the 14-item checklist as code, the completeness gate and the manifest builder (task T-12; F6-12 merge).

`CHECKLIST` lists the 14 items and the paths each needs. A run missing an item is not marked complete: `completeness_gate` downgrades a COMPLETE
run to PARTIAL with the flag MANIFEST_INCOMPLETE (the spec says only "not marked complete"; the PARTIAL word is this package's pick, UNVERIFIED).
Execution items (M01, M05 partly, M06, M09, M11, M13) come from `genoarch_prov.execution_manifest`; this module fills the rest from the as-of
resolution, the build and lift report, the licence gate results and the configuration, and never edits `genoarch_prov` or `genoarch_dag`.
Item M14 (input hashes) stays local: `export_view` removes it, and `privacy_issues` flags variant keys and genotype fields (SF5 section 12).
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any, Iterable, Mapping, Optional, Sequence

from genoarch_interop import is_canonical_key

from ._common import Issue, doc_digest, get_path
from .asof import calibration_gap_days
from .licence import GateResult, run_taint
from .models import AsOfResolution

CHECKLIST: dict[str, list[str]] = {
    "M01 identity": ["run.run_id", "run.started_at", "run.finished_at"],
    "M02 as-of": ["asof.requested", "asof.rule", "asof.mode", "asof.replay"],
    "M03 pins": [
        "pins[].resource_id",
        "pins[].release_id",
        "pins[].sha256",
        "pins[].released_at",
        "pins[].date_quality",
        "pins[].source_url",
        "pins[].licence_class",
        "pins[].snapshot_gap_days",
    ],
    "M04 build": ["build.declared", "build.determined", "build.lift_route", "build.chain_sha256", "build.lift_report_sha256"],
    "M05 code": ["code.platform_git_sha", "code.lockfile_sha256", "code.stage_versions"],
    "M06 containers": ["containers"],
    "M07 models": ["models[].model_id", "models[].revision"],
    "M08 prompts": ["prompts[].prompt_id", "prompts[].version", "prompts[].sha256"],
    "M09 randomness": ["random.seeds", "random.decoding"],
    "M10 config": [
        "config.operator_profile",
        "config.profile_sha256",
        "config.calibration_artefacts[].id",
        "config.calibration_artefacts[].fit_asof",
        "config.calibration_gap_days",
    ],
    "M11 determinism": ["determinism[].stage", "determinism[].deterministic", "determinism[].replay_mode"],
    "M12 licence": ["licence.run_taint", "licence.withheld?", "licence.attributions"],
    "M13 outputs": ["outputs[].name", "outputs[].sha256", "prov.event_seq_first", "prov.event_seq_last"],
    "M14 inputs (local only, never exported)": ["inputs[].name", "inputs[].sha256"],
}
LOCAL_ONLY_ITEM = "M14 inputs (local only, never exported)"
CHECKLIST_SIZE = 14
MANIFEST_INCOMPLETE = "MANIFEST_INCOMPLETE"
_FORBIDDEN_FIELDS = frozenset({"variant", "variants", "genotype", "genotypes", "hgvs", "case_ref", "governance_id", "coordinates"})


def check_manifest(manifest: Mapping[str, Any], *, items: Optional[Iterable[str]] = None) -> list[str]:
    """The checklist items that are missing or empty in a manifest (empty list when complete). A path ending in `?` may hold an empty list or mapping."""
    wanted = list(items) if items is not None else list(CHECKLIST)
    missing: list[str] = []
    for item in wanted:
        for path in CHECKLIST[item]:
            allow_empty = path.endswith("?")
            values = get_path(manifest, path.rstrip("?").split("."))
            if any(v is None or v == "" or (v in ({}, []) and not allow_empty) for v in values):
                missing.append(item)
                break
    return missing


@dataclass(frozen=True)
class CompletenessResult:
    """The gate's answer: whether the manifest is complete, what is missing and the run status to record."""

    complete: bool
    missing: tuple[str, ...]
    run_status: str
    flag: Optional[str]

    def to_dict(self) -> dict[str, Any]:
        return {"complete": self.complete, "missing": list(self.missing), "run_status": self.run_status, "flag": self.flag}


def completeness_gate(manifest: Mapping[str, Any], run_status: str = "COMPLETE") -> CompletenessResult:
    """A run missing a checklist item is not marked complete: COMPLETE becomes PARTIAL with the flag MANIFEST_INCOMPLETE; other statuses are kept."""
    missing = tuple(check_manifest(manifest))
    if missing and run_status == "COMPLETE":
        return CompletenessResult(False, missing, "PARTIAL", MANIFEST_INCOMPLETE)
    return CompletenessResult(not missing, missing, run_status, MANIFEST_INCOMPLETE if missing else None)


def apply_completeness_gate(record: Mapping[str, Any], manifest: Mapping[str, Any]) -> tuple[dict[str, Any], CompletenessResult]:
    """A copy of a `genoarch_dag` run record dictionary with the gate applied to its status; the original is not touched."""
    result = completeness_gate(manifest, str(record.get("status", "COMPLETE")))
    out = copy.deepcopy(dict(record))
    out["status"] = result.run_status
    out["manifest_complete"] = result.complete
    out["manifest_missing"] = list(result.missing)
    return out, result


def export_view(manifest: Mapping[str, Any]) -> dict[str, Any]:
    """The manifest as it may leave the platform: item M14 (input hashes) removed, because S02 bars digests of case input from egress."""
    out = copy.deepcopy(dict(manifest))
    out.pop("inputs", None)
    return out


def privacy_issues(manifest: Mapping[str, Any]) -> list[Issue]:
    """Flag variant keys in any string and any forbidden field name anywhere in the manifest (SF5 section 12: no coordinates in manifests)."""
    found: list[Issue] = []

    def walk(node: Any, path: str) -> None:
        if isinstance(node, Mapping):
            for key, value in node.items():
                if str(key).lower() in _FORBIDDEN_FIELDS:
                    found.append(Issue("MANIFEST_FORBIDDEN_FIELD", f"{path}.{key}", "variant, genotype and case reference fields never enter a manifest"))
                walk(value, f"{path}.{key}")
        elif isinstance(node, (list, tuple)):
            for index, value in enumerate(node):
                walk(value, f"{path}[{index}]")
        elif isinstance(node, str) and is_canonical_key(node):
            found.append(Issue("MANIFEST_VARIANT_COORDINATE", path, "a variant key is a coordinate; manifests carry none"))

    walk(manifest, "$")
    return found


def manifest_digest(manifest: Mapping[str, Any]) -> str:
    """SHA-256 of the exported view's canonical JSON (the hash an output record can cite)."""
    return doc_digest(export_view(manifest))


def build_manifest(
    resolution: AsOfResolution,
    *,
    execution: Mapping[str, Any],
    code: Mapping[str, Any],
    build: Mapping[str, Any],
    models: Sequence[Mapping[str, Any]],
    prompts: Sequence[Mapping[str, Any]],
    config: Mapping[str, Any],
    gate_results: Sequence[GateResult],
    attributions: Sequence[str],
    inputs: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Assemble the 14 items. `execution` is the dictionary `genoarch_prov.execution_manifest` returns; `code` adds the platform git sha and the lockfile hash
    to its stage versions; `config` carries the operator profile, the profile hash and the calibration artefacts (each with `id` and `fit_asof`)."""
    artefacts = []
    for artefact in config.get("calibration_artefacts", []):
        item = dict(artefact)
        item["calibration_gap_days"] = calibration_gap_days(resolution.knowledge_asof, str(artefact["fit_asof"]))
        artefacts.append(item)
    gaps = [a["calibration_gap_days"] for a in artefacts]
    pins = [
        {
            k: getattr(p, k)
            for k in (
                "resource_id",
                "release_id",
                "sha256",
                "released_at",
                "date_quality",
                "source_url",
                "licence_class",
                "snapshot_gap_days",
                "status",
                "direction",
            )
        }
        for p in resolution.pins
    ]
    merged_code = {**dict(execution.get("code", {})), **dict(code)}
    return {
        "run": dict(execution.get("run", {})),
        "asof": {"requested": resolution.knowledge_asof, "rule": resolution.rule, "mode": resolution.mode, "replay": resolution.replay},
        "pins": pins,
        "build": dict(build),
        "code": merged_code,
        "containers": dict(execution.get("containers", {})),
        "models": [dict(m) for m in models],
        "prompts": [dict(p) for p in prompts],
        "random": dict(execution.get("random", {})),
        "config": {
            **{k: v for k, v in config.items() if k != "calibration_artefacts"},
            "calibration_artefacts": artefacts,
            "calibration_gap_days": max(gaps) if gaps else None,
        },
        "determinism": [dict(d) for d in execution.get("determinism", [])],
        "licence": {"run_taint": run_taint(gate_results), "withheld": [w.to_dict() for w in resolution.withheld], "attributions": list(attributions)},
        "outputs": [dict(o) for o in execution.get("outputs", [])],
        "prov": execution.get("prov") or {},
        "inputs": [dict(i) for i in inputs],
    }
