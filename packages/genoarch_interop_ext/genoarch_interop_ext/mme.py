"""Matchmaker Exchange serialiser, prepared and never sent (SF4 task 14, sections 4.1 and 4.2; flag LICENCE: the MME terms and the node EULA are
unread and stay S08's).

The field names come from SF4's crosswalk file, which was read in this session: `patient.sex` (FEMALE or MALE), `patient.ageOfOnset`, `patient.inheritanceMode`
(HPO ids), `features[].id` with `observed` yes or no, `genomicFeatures[].gene.id` (Ensembl preferred, then Entrez, never a symbol), `genomicFeatures[].variant`
(assembly, referenceName, start 0-based, end exclusive, referenceBases, alternateBases), `zygosity` 1 or 2, and `patient.disorders[].id` (MIM: or
Orphanet:). The
media type and the contact rule (typed by the person, never defaulted) are those of `genoarch_routing.exports` (S08 section 3). Nothing from the MME text was
checked (UNVERIFIED), and nothing is sent: the result says `prepared_not_sent`.

Gate: any MME export needs a live attestation (SF4 section 2). Scope `level1_terms` suffices without variants; with variants the scope must be
`level2_phenotype_variant`. A variant on the mitochondrion cannot be sent (referenceName allows 1 to 22, X and Y), and a gene without an Ensembl or Entrez id
in the pinned crosswalk is listed as unresolved, not sent as a symbol.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any, Optional

from genoarch_interop import MmeCoordinates, export_id, mme_coordinates
from genoarch_schema import CaseSpec

from .common import RUO_NOTICE_EXT, digest
from .crosswalk import Crosswalk
from .settings import DEFAULT_SETTINGS, Settings

PROFILE = "mme/out/1"
MME_DISORDER_PREFIXES = ("MIM:", "Orphanet:")  # SF4 4.1 and crosswalk X24; section 4.2 says "MIM: ids only" (conflict listed in the README); one-line switch
INHERITANCE_HPO = {"AD": "HP:0000006", "AR": "HP:0000007", "XLD": "HP:0001423", "XLR": "HP:0001419", "MT": "HP:0001427"}  # crosswalk X05
SEX_MME = {"F": "FEMALE", "M": "MALE"}  # crosswalk X03: OTHER is never written; unknown is left out
ZYGOSITY = {"het": 1, "hom": 2}  # crosswalk X17: zygosity 1 or 2
CONTACT_FIELDS = ("name", "href")


class MmeRefused(ValueError):
    """An export that is not built: `code` is stable and the message holds no input."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class MmeExport:
    """SF4's `ExportResult` for the `mme` target. The body is prepared for a person to review; it was not sent."""

    artefact: dict[str, Any]
    sidecar: dict[str, Any]
    loss_manifest: list[dict[str, str]]
    ruo_notice: str
    content_sha256: str

    def to_dict(self) -> dict[str, Any]:
        """The five SF4 parts as one JSON-like dict."""
        return {
            "artefact": self.artefact,
            "sidecar": self.sidecar,
            "loss_manifest": self.loss_manifest,
            "ruo_notice": self.ruo_notice,
            "content_sha256": self.content_sha256,
        }


def _typed_contact(contact: Optional[Mapping[str, str]]) -> dict[str, str]:
    if not contact or set(contact) != set(CONTACT_FIELDS) or any(not str(contact[f]).strip() for f in CONTACT_FIELDS):
        raise MmeRefused("E_MME_CONTACT")
    return {f: str(contact[f]) for f in CONTACT_FIELDS}


def prepare_mme_export(
    case: CaseSpec,
    *,
    contact: Optional[Mapping[str, str]],
    attestation: Any,
    on: date,
    crosswalk: Optional[Crosswalk] = None,
    gene_for_variant: Optional[Mapping[str, str]] = None,
    disorders: Sequence[str] = (),
    include_variants: bool = False,
    settings: Settings = DEFAULT_SETTINGS,
) -> MmeExport:
    """Prepare an MME patient body for a person to review. Raises `MmeRefused` (`E_MME_ATTESTATION`, `E_MME_CONTACT`, `E_MME_NO_CROSSWALK`,
    `E_MME_NO_PHENOTYPE`).

    `gene_for_variant` maps a variant key to an HGNC id (from the annotation stage); the crosswalk turns it into an Ensembl or Entrez id. The attestation is
    checked with `genoarch_routing.consent.attestation_is_live` on the day `on` (the caller passes the day; nothing reads a clock).
    """
    from genoarch_routing.consent import attestation_is_live
    from genoarch_routing.exports import MME_MEDIA_TYPE

    settings.require("D-SF4-3")
    scope = "level2_phenotype_variant" if include_variants else "level1_terms"
    if not attestation_is_live(attestation, scope=scope, on=on):
        raise MmeRefused("E_MME_ATTESTATION")
    typed = _typed_contact(contact)
    if not case.phenotype_terms:
        raise MmeRefused("E_MME_NO_PHENOTYPE")
    if include_variants and case.variants and crosswalk is None:
        raise MmeRefused("E_MME_NO_CROSSWALK")
    manifest: list[dict[str, str]] = []
    unresolved: list[dict[str, str]] = []
    patient: dict[str, Any] = {
        "id": export_id(case),
        "contact": typed,
        "features": [{"id": t.hpo_id, "observed": "yes" if t.status == "present" else "no"} for t in case.phenotype_terms],
    }
    if case.sex in SEX_MME:
        patient["sex"] = SEX_MME[case.sex]
    else:
        manifest.append({"field": "sex", "reason": "unknown_not_written"})
    if case.onset_hpo:
        patient["ageOfOnset"] = case.onset_hpo
    known = [m for m in case.inheritance_models if m != "unknown"]
    if len(known) == 1 and known[0] in INHERITANCE_HPO:
        patient["inheritanceMode"] = INHERITANCE_HPO[known[0]]
    elif known:
        manifest.append({"field": "inheritance_models", "reason": "one_value_only"})
    chosen = sorted({d for d in disorders if isinstance(d, str) and d.startswith(MME_DISORDER_PREFIXES)})
    manifest += [{"field": "disorder", "reason": "prefix_not_allowed"} for d in sorted(set(disorders) - set(chosen))]
    if chosen:
        patient["disorders"] = [{"id": d} for d in chosen]
    features: list[dict[str, Any]] = []
    if include_variants:
        for entry in case.variants:
            hgnc = (gene_for_variant or {}).get(entry.key)
            gene_id = None
            if hgnc is not None and crosswalk is not None:
                gene_id = crosswalk.map_gene(hgnc, "ensembl_gene_id")["value"] or crosswalk.map_gene(hgnc, "ncbi_gene_id")["value"]
            coords = mme_coordinates(entry.key, case.assembly or "")
            if gene_id is None or not isinstance(coords, MmeCoordinates):
                unresolved.append(
                    {"variant_index": str(len(unresolved)), "reason": "no_gene_id" if gene_id is None else str(getattr(coords, "code", "no_coordinates"))}
                )
                continue
            feature: dict[str, Any] = {"gene": {"id": gene_id}, "variant": coords.to_dict()}
            if entry.calls.get("P") in ZYGOSITY:
                feature["zygosity"] = ZYGOSITY[entry.calls["P"]]
            features.append(feature)
    else:
        if case.variants:
            manifest.append({"field": "variants", "reason": "level_2_only"})
    if features:
        patient["genomicFeatures"] = features
    if case.pedigree:
        manifest.append({"field": "pedigree", "reason": "no_slot"})
    manifest.sort(key=lambda m: (m["field"], m["reason"]))
    artefact = {"kind": "mme", "media_type": MME_MEDIA_TYPE, "prepared_not_sent": True, "body": {"patient": patient}}
    sidecar = {
        "profile": PROFILE,
        "ruo": True,
        "licence_status": "UNVERIFIED",
        "level": 2 if include_variants else 1,
        "unresolved": unresolved,
        "spec_hash": case.spec_hash(),
        "default_assumed": settings.label("D-SF4-3"),
    }
    body = {"artefact": artefact, "sidecar": sidecar, "loss_manifest": manifest, "ruo_notice": RUO_NOTICE_EXT}
    return MmeExport(artefact, sidecar, manifest, RUO_NOTICE_EXT, digest(body))


__all__ = ["CONTACT_FIELDS", "INHERITANCE_HPO", "MME_DISORDER_PREFIXES", "PROFILE", "SEX_MME", "ZYGOSITY", "MmeExport", "MmeRefused", "prepare_mme_export"]
