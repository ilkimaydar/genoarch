"""Phenopacket v2 exporter, level 1 only (SF4 sections 2, 4.2 and 7), built on IMP01's `to_phenopacket`.

Level 1 writes the phenotype terms (present, and excluded with `excluded: true`), the sex and the metadata, nothing else. It adds what SF4 asks:

* no `Diagnosis` and no `genomicInterpretations`: one interpretation `{id, progressStatus: UNSOLVED}`, so the file can never read as a solved case;
* a research-use-only notice in `metaData.externalReferences`;
* an export id (`exp_` and 16 letters) derived from the question view, never the caller's case id;
* a sidecar (`phenopacket-v2/out/1`) that carries the spec hash, the run options, the names (never the values) of the fields that had no slot, and
  optionally the stage entries of the cascade (abstentions travel with their reason; see `abstention.py`);
* a loss manifest that lists exactly the CaseSpec fields that held data and did not travel, so that no loss is undeclared (a test measures it by a round trip);
* `content_sha256`, the bare hex SHA-256 of the canonical JSON of the four parts above, so two runs of the same case give the same bytes.

Level 2 (variants and pedigree in the sidecar) and the MME serialiser need S08's consent attestation and are not built in R1: `level=2` is refused.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Optional

from genoarch_schema import CaseSpec, canonical_json, sha256_hex, to_phenopacket

from ._version import __version__
from .abstention import export_stage_entries
from .phenopacket_in import SCHEMA_VERSION_WRITTEN

PROFILE_OUT = "phenopacket-v2/out/1"
RUO_NOTICE = "Research use only. Not a clinical report and not a diagnosis. This file lists phenotype terms and sex only."
RUO_REFERENCE_ID = "udp:ruo-notice"
DEFAULT_CREATED_BY = f"genoarch_interop {__version__}"
DEFAULT_ENGINE_MODE = "blended"
DEFAULT_UNIVERSE = ["DECIPHER", "OMIM", "ORPHA"]


class ExportRefused(ValueError):
    """An export that is not built: `code` is `E_LEVEL_NOT_BUILT`."""

    def __init__(self, code: str, hint: str):
        super().__init__(f"{code}: {hint}")
        self.code = code


@dataclass(frozen=True)
class ExportResult:
    """SF4's `ExportResult`: the Phenopacket, its sidecar, the loss manifest, the notice and the content hash."""

    artefact: dict[str, Any]
    sidecar: dict[str, Any]
    loss_manifest: list[dict[str, str]]
    ruo_notice: str
    content_sha256: str

    def to_dict(self) -> dict[str, Any]:
        """The five parts as one JSON-like dict."""
        return {
            "artefact": self.artefact, "sidecar": self.sidecar, "loss_manifest": self.loss_manifest, "ruo_notice": self.ruo_notice,
            "content_sha256": self.content_sha256,
        }

    def to_json(self) -> str:
        """Canonical JSON of `to_dict()`: the same case always gives the same text."""
        return canonical_json(self.to_dict())


def lost_fields(case: CaseSpec) -> list[str]:
    """The names of the CaseSpec fields that hold data a level-1 export cannot carry (sorted). Names only, never values."""
    names = []
    if case.variants:
        names.append("variants")
    if case.pedigree:
        names.append("pedigree")
    if case.assembly is not None:
        names.append("assembly")
    if case.inheritance_models != ["unknown"]:
        names.append("inheritance_models")
    if case.onset_hpo is not None:
        names.append("onset_hpo")
    if case.modifier_hpo:
        names.append("modifier_hpo")
    if case.prior_tests:
        names.append("prior_tests")
    if case.prior_tests_status != "UNKNOWN":
        names.append("prior_tests_status")
    return sorted(names)


_LETTERS = str.maketrans("0123456789abcdef", "abcdefghijklmnop")


def export_id(case: CaseSpec) -> str:
    """A deterministic export id (`exp_` and 16 letters a to p, 64 bits) derived from the question view, so it never equals or reveals the caller's case id.

    The hash digits are written as letters because IMP01's identifier screen rejects long digit runs, which a hex string would sometimes contain.
    """
    return "exp_" + sha256_hex({"export_of": case.question_view()})[:16].translate(_LETTERS)


def export_level1(
    case: CaseSpec,
    *,
    hpo_version: str,
    level: int = 1,
    created: Optional[str] = None,
    created_by: str = DEFAULT_CREATED_BY,
    stages: Optional[Sequence[Mapping[str, Any]]] = None,
    allow_inferred: bool = False,
) -> ExportResult:
    """Export a CaseSpec as a level-1 Phenopacket with sidecar, loss manifest and notice. See the module docstring for what level 1 holds.

    `hpo_version` is required (the CaseSpec does not know the HPO release) and must be a plain label. `stages` are optional stage records for the sidecar's
    cascade entries (see `export_stage_entries`). Level 2 raises `ExportRefused`.
    """
    if level != 1:
        raise ExportRefused("E_LEVEL_NOT_BUILT", "only level 1 is built; level 2 and MME need an S08 consent attestation and come later")
    identifier = export_id(case)
    artefact = to_phenopacket(
        case, hpo_version=hpo_version, packet_id=identifier, subject_id=identifier, created=created, created_by=created_by,
    )
    artefact["interpretations"] = [{"id": "interp-1", "progressStatus": "UNSOLVED"}]
    artefact["metaData"]["externalReferences"] = [{"id": RUO_REFERENCE_ID, "description": RUO_NOTICE}]
    artefact["metaData"]["phenopacketSchemaVersion"] = SCHEMA_VERSION_WRITTEN
    lost = lost_fields(case)
    manifest = [{"field": name, "reason": "no_slot_at_level_1"} for name in lost]
    sidecar: dict[str, Any] = {
        "profile": PROFILE_OUT, "level": 1, "ruo": True, "spec_hash": case.spec_hash(), "hpo_resource_version": hpo_version,
        "schema_version": SCHEMA_VERSION_WRITTEN, "not_exported": lost,
        "run_options": {"requested_stages": list(case.requested_stages), "engine_mode": case.engine_mode, "universe": list(case.universe)},
    }
    if stages is not None:
        exported = export_stage_entries(stages, allow_inferred=allow_inferred)
        sidecar["stages"] = exported.entries
        manifest += [{"field": item["field"], "reason": item["reason"]} for item in exported.loss_manifest]
    body = {"artefact": artefact, "sidecar": sidecar, "loss_manifest": manifest, "ruo_notice": RUO_NOTICE}
    return ExportResult(artefact, sidecar, manifest, RUO_NOTICE, sha256_hex(body))


__all__ = ["DEFAULT_CREATED_BY", "PROFILE_OUT", "RUO_NOTICE", "ExportRefused", "ExportResult", "export_id", "export_level1", "lost_fields"]
