"""S07 backlog task 2: the offline core of `s07-prep`, the step the researcher runs at their own site (research use only).

`s07-prep` turns a local record of candidate-level results (what a DROP-class pipeline fitted) into the strict S07 bundle and a manifest. Results mode only:
counts, reads and genotypes never leave. This module is the pure transform. It does NOT run DROP, build or ship a container image, or reach a network; the
container wrapper waits for the distribution decision (OD-054, default A: an open-source container the user runs locally) and is listed as not built.

What it does, in this order:

1. Refuses a record that holds raw data by key name (reads, fastq, bam, vcf, genotypes, count matrices): `BundleInvalid` with paths, never values.
2. Hashes the candidate list (the pre-registration of section 4): the digest depends on the candidates alone, so no result row can change it, and the
   manifest keeps it for the later check that the list was not edited after the results were seen.
3. Replaces a pipeline's `params` by `params_sha256` and keeps only the fields of the S07 models; every other field (sample names, run ids, file paths, gene
   ids) is dropped and its path is listed in the manifest (the path, never the value).
4. Validates the result with `genoarch_omics.parse_model(S07Input, ...)`, so the bundle that leaves is the bundle S07 accepts.

The local record's layout is this package's own (S07 section 3 names DROP and `s07-prep` but no export format; DROP's real export columns are UNVERIFIED).
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from genoarch_omics import BundleInvalid, S07Input, parse_model
from genoarch_omics.models import Candidate, Lane, LaneRow, Reference
from genoarch_schema import sha256_hex
from genoarch_schema.case import VariantKey, identifier_shape
from pydantic import TypeAdapter, ValidationError

from .defaults import ASSUMED, RUO_NOTICE, AssumedDefaults

RAW_KEY = re.compile(r"(^|_)(reads?|fastq|fq|bam|cram|vcf|bcf|genotypes?|gt|counts_matrix|count_matrix|raw_counts|read_ids?|read_names?)($|_)", re.IGNORECASE)
"""Key names that mean raw data (S07 section 2: raw reads are never accepted). The match is on the key, so a refused record is never echoed."""
RNA_LANES = ("expression", "splicing", "allelic")
NOTICE_KEY = "synthetic_notice"
TOP_LEVEL_DROP = (NOTICE_KEY,)
_VARIANT_KEY = TypeAdapter(VariantKey)


class PrepRefused(ValueError):
    """The record cannot be prepared under the decisions in force. `code` names the rule; no input value is repeated."""

    def __init__(self, code: str, detail: str):
        super().__init__(f"{code}: {detail}")
        self.code = code


@dataclass(frozen=True)
class PrepResult:
    """The strict bundle and the manifest that goes beside it (never inside it: the S07 schema refuses extra fields)."""

    bundle: dict[str, Any]
    manifest: dict[str, Any]


def pipeline_fingerprint(tool: str, version: str, params: Mapping[str, Any]) -> dict[str, str]:
    """The `pipeline` object of S07 section 2: tool, version and the SHA-256 of the canonical parameters."""
    return {"tool": tool, "version": version, "params_sha256": sha256_hex(dict(params))}


def candidate_list_digest(candidates: list[Mapping[str, Any]]) -> str:
    """SHA-256 over the candidates in id order, with every field the S07 `Candidate` model holds (section 4: the list is hashed before any RNA result
    is seen)."""
    models = sorted((parse_model(Candidate, dict(item)) for item in candidates), key=lambda c: c.id)  # a refusal names places only (BundleInvalid)
    return sha256_hex([m.model_dump(mode="json") for m in models])


def raw_data_paths(node: Any, path: str = "$") -> list[str]:
    """Paths of keys whose names mean raw data (reads, genotypes, count matrices), anywhere in a JSON-like tree."""
    found: list[str] = []
    if isinstance(node, Mapping):
        for key, value in node.items():
            here = f"{path}.{key}"
            if isinstance(key, str) and RAW_KEY.search(key):
                found.append(here)
            found.extend(raw_data_paths(value, here))
    elif isinstance(node, list):
        for index, value in enumerate(node):
            found.extend(raw_data_paths(value, f"{path}[{index}]"))
    return found


def _keep(node: Mapping[str, Any], allowed: set[str], path: str, stripped: list[str]) -> dict[str, Any]:
    out = {}
    for key, value in node.items():
        if key in allowed:
            out[key] = value
        else:
            stripped.append(f"{path}.{key}")
    return out


def strip_to_schema(local: Mapping[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Keep only the fields of the S07 models; return the clean bundle and the paths of what was dropped. `params` of a pipeline become `params_sha256`."""
    stripped: list[str] = []
    top = _keep(local, set(S07Input.model_fields), "$", stripped)
    top["candidates"] = [_keep(c, set(Candidate.model_fields), f"$.candidates[{i}]", stripped) for i, c in enumerate(local.get("candidates", []))]
    lanes = []
    for i, lane in enumerate(local.get("lanes", [])):
        base = f"$.lanes[{i}]"
        clean = _keep(lane, set(Lane.model_fields), base, stripped)
        pipeline = dict(lane.get("pipeline", {}))
        if "params" in pipeline:
            pipeline["params_sha256"] = sha256_hex(dict(pipeline.pop("params")))
        clean["pipeline"] = _keep(pipeline, {"tool", "version", "params_sha256"}, f"{base}.pipeline", stripped)
        clean["reference"] = _keep(lane.get("reference", {}), set(Reference.model_fields), f"{base}.reference", stripped)
        clean["rows"] = [_keep(r, set(LaneRow.model_fields), f"{base}.rows[{j}]", stripped) for j, r in enumerate(lane.get("rows", []))]
        lanes.append(clean)
    top["lanes"] = lanes
    return top, stripped


def prepare(local: Mapping[str, Any], settings: AssumedDefaults = ASSUMED) -> PrepResult:
    """Prepare the strict bundle and manifest from a local record, under OD-054 and OD-028 (defaults A: results mode, user-run)."""
    if settings.option("OD-054") == "B":
        raise PrepRefused("HOSTED_PIPELINE", "a hosted pipeline conflicts with the PHI rule (OD-054 option B is not built)")
    if settings.option("OD-028") == "B":
        raise PrepRefused("REPLACEMENT_NOT_BUILT", "permissive replacement methods are not built (OD-028 option B)")
    raw = raw_data_paths(local)
    if raw:
        raise BundleInvalid(sorted(raw))
    clean, stripped = strip_to_schema(local)
    for index, candidate in enumerate(clean["candidates"]):
        variant = candidate.get("variant")
        if variant is not None:
            try:
                _VARIANT_KEY.validate_python(variant)
            except ValidationError:
                raise BundleInvalid([f"$.candidates[{index}].variant"]) from None  # the place only; the value is never repeated
    digest = candidate_list_digest(clean["candidates"])  # depends on the candidates alone: no result row can change it
    drop = set()
    if settings.option("OD-054") == "C":
        drop |= set(RNA_LANES)
    if settings.option("OD-028") == "C":
        drop |= {"protein"}
    dropped = [lane["lane"] for lane in clean["lanes"] if lane["lane"] in drop]
    clean["lanes"] = [lane for lane in clean["lanes"] if lane["lane"] not in drop]
    bundle = parse_model(S07Input, clean)
    odd = [kind for kind in (identifier_shape(str(v), digit_runs=False, phone=False) for v in (bundle.tissue, bundle.case_id)) if kind]
    if odd:
        raise BundleInvalid(["$.case_id or $.tissue looks like an identifier"])
    out = bundle.model_dump(mode="json")
    manifest: dict[str, Any] = {
        "tool": "s07-prep",
        "mode": "results",
        "candidate_list_digest": digest,
        "k_tests": bundle.k_tests,
        "lanes": [{"lane": lane.lane, "pipeline": dict(lane.pipeline), "rows": len(lane.rows)} for lane in bundle.lanes],
        "lanes_dropped_by_decision": dropped,
        "stripped_paths": sorted(stripped),
        "default_assumed": settings.labels("OD-054", "OD-028", "OD-005"),
        "container_image": "NOT BUILT (needs the distribution decision OD-054 and a network build)",
        "research_use_only": RUO_NOTICE,
    }
    if NOTICE_KEY in local:
        manifest[NOTICE_KEY] = local[NOTICE_KEY]
    return PrepResult(out, manifest)


def verify_preregistration(manifest: Mapping[str, Any], bundle: Mapping[str, Any]) -> list[str]:
    """Problems found when the bundle's candidate list or test count no longer matches the manifest's digest and K. An empty list means they match."""
    problems = []
    if candidate_list_digest(list(bundle.get("candidates", []))) != manifest.get("candidate_list_digest"):
        problems.append("candidate list differs from the digest taken before the results were read")
    k = sum(len(lane.get("rows", [])) for lane in bundle.get("lanes", []))
    if k != manifest.get("k_tests"):
        problems.append("the number of tests differs from the manifest")
    return problems
