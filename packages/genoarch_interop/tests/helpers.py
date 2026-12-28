"""Shared helpers for the genoarch_interop tests: builders for SYNTHETIC documents, fixture access and the golden-file check."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Optional

TESTS = Path(__file__).resolve().parent
PACKAGE = TESTS.parent
FIXTURES = TESTS / "fixtures"
GOLDEN = TESTS / "golden"
VECTORS = PACKAGE / "vectors" / "variant_key.vectors.json"
UPDATE = os.environ.get("GENOARCH_UPDATE_GOLDEN") == "1"


def fixture_text(*parts: str) -> str:
    return FIXTURES.joinpath(*parts).read_text(encoding="utf-8")


def fixture_json(*parts: str) -> Any:
    return json.loads(fixture_text(*parts))


def check_golden(name: str, text: str) -> None:
    """Compare `text` with `golden/<name>` byte for byte; with GENOARCH_UPDATE_GOLDEN=1 write it instead (review the diff before committing)."""
    path = GOLDEN / name
    if UPDATE:
        path.write_text(text, encoding="utf-8")
    assert path.read_text(encoding="utf-8") == text, f"golden file {name} differs; rerun with GENOARCH_UPDATE_GOLDEN=1 only if the change is intended"


def hp_resource(version: str = "2026-12-09") -> dict[str, str]:
    return {
        "id": "hp",
        "name": "human phenotype ontology",
        "url": "http://purl.obolibrary.org/obo/hp.owl",
        "version": version,
        "namespacePrefix": "HP",
        "iriPrefix": "http://purl.obolibrary.org/obo/HP_",
    }


def meta(version: Optional[str] = "2.0", hp: str = "2026-12-09") -> dict[str, Any]:
    out: dict[str, Any] = {"created": "2026-12-23T00:00:00Z", "createdBy": "SYN-CURATOR-0000", "resources": [hp_resource(hp)]}
    if version is not None:
        out["phenopacketSchemaVersion"] = version
    return out


def genomic_interpretation(
    *,
    vcf: Optional[dict[str, Any]] = None,
    hgvs: Optional[tuple[str, str]] = None,
    state: Optional[str] = "GENO:0000135",
    subject: Optional[str] = "SYN-P",
    status: str = "CANDIDATE",
) -> dict[str, Any]:
    descriptor: dict[str, Any] = {"id": "syn-var", "moleculeContext": "genomic"}
    if vcf is not None:
        descriptor["vcfRecord"] = vcf
    if hgvs is not None:
        descriptor["expressions"] = [{"syntax": hgvs[0], "value": hgvs[1]}]
    if state is not None:
        descriptor["allelicState"] = {"id": state, "label": "state"}
    out: dict[str, Any] = {
        "interpretationStatus": status,
        "variantInterpretation": {
            "acmgPathogenicityClassification": "NOT_PROVIDED",
            "therapeuticActionability": "UNKNOWN_ACTIONABILITY",
            "variationDescriptor": descriptor,
        },
    }
    if subject is not None:
        out["subjectOrBiosampleId"] = subject
    return out


def vcf_record(chrom: str = "chr7", pos: Any = 100000100, ref: str = "C", alt: str = "T", assembly: str = "hg38") -> dict[str, Any]:
    return {"genomeAssembly": assembly, "chrom": chrom, "pos": pos, "ref": ref, "alt": alt}


def phenopacket(
    present: Any = ("HP:0001250",),
    excluded: Any = (),
    *,
    sex: Optional[str] = "FEMALE",
    subject: str = "SYN-P",
    variants: Any = (),
    version: Optional[str] = "2.0",
    hp: str = "2026-12-09",
    pid: str = "SYN-PP-1",
    extra: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    features = [{"type": {"id": t, "label": "term"}} for t in present] + [{"type": {"id": t, "label": "term"}, "excluded": True} for t in excluded]
    doc: dict[str, Any] = {"id": pid, "subject": {"id": subject}, "phenotypicFeatures": features, "metaData": meta(version, hp)}
    if sex is not None:
        doc["subject"]["sex"] = sex
    if variants:
        doc["interpretations"] = [
            {
                "id": "SYN-INT",
                "progressStatus": "IN_PROGRESS",
                "diagnosis": {"disease": {"id": "MONDO:0000001", "label": "disease"}, "genomicInterpretations": list(variants)},
            }
        ]
    doc.update(extra or {})
    return doc


def person(iid: str, father: str = "0", mother: str = "0", sex: str = "UNKNOWN_SEX", status: str = "UNKNOWN_STATUS") -> dict[str, str]:
    return {"familyId": "SYN-FAM", "individualId": iid, "paternalId": father, "maternalId": mother, "sex": sex, "affectedStatus": status}


def trio_family(proband: Optional[dict[str, Any]] = None, *, consanguinity: Optional[bool] = None) -> dict[str, Any]:
    proband = proband if proband is not None else phenopacket(present=("HP:0001250", "HP:0001263"), excluded=("HP:0001252",))
    doc: dict[str, Any] = {
        "id": "SYN-FAM-01",
        "proband": proband,
        "relatives": [
            {"id": "SYN-FAM-01-F", "subject": {"id": "SYN-F", "sex": "MALE"}, "metaData": meta()},
            {"id": "SYN-FAM-01-M", "subject": {"id": "SYN-M", "sex": "FEMALE"}, "metaData": meta()},
        ],
        "pedigree": {
            "persons": [
                person("SYN-P", "SYN-F", "SYN-M", "FEMALE", "AFFECTED"),
                person("SYN-F", sex="MALE", status="UNAFFECTED"),
                person("SYN-M", sex="FEMALE", status="UNAFFECTED"),
            ]
        },
        "metaData": meta(),
    }
    if consanguinity is not None:
        doc["consanguinousParents"] = consanguinity
    return doc
