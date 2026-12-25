"""SYNTHETIC replay fixtures for the S14 worked example, built through the real adapter so the request keys match.

Every body below is invented for contract testing: invented genes (GENE_C, GENE_D), an invented compound (SYNTHAMIDE), invented identifiers, invented
numbers. No live response was read for any source, so each fixture header lists the envelope and block fields as UNVERIFIED shapes, except the field
names the specification itself gives (`oeUpper`, `logLR`, `criticalValue`, `set_id`, `effective_time`, `whyStopped`, `receivedate`, and so on).

`write_fixtures(directory)` writes `synthetic/SYNTHETIC_s14_*.json` files in the `genoarch_connectors` fixture format. The files are generated, never
edited by hand: a test regenerates them and compares the bytes.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Optional

from genoarch_connectors.fixtures_io import SYNTHETIC, Fixture, write_fixture
from genoarch_connectors.wire import Response, compact_json_bytes

from .models import S14Input
from .sources import SOURCES, SafetySourceAdapter

PIN_OT = "Open Targets Platform 26.09 (SYNTHETIC pin)"

_GWAS_REGION = {"gene_start": 100_000, "gene_end": 120_000}


def _ot_target_body(name: str) -> dict[str, Any]:
    """Open Targets target answer for the two synthetic genes."""
    if name == "GENE_C":
        return {
            "pin": PIN_OT,
            "release": "26.09",
            "released": "2026-09",
            "total_rows": 41,
            "blocks": {
                "geneticConstraint": [
                    {"constraintType": "lof", "oeUpper": 0.31},
                    {"constraintType": "syn", "oeUpper": 1.05},
                    {"constraintType": "mis", "oeUpper": 0.9},
                ],
                "mousePhenotypes": [
                    {
                        "id": "SYNTH:MGI_1",
                        "phenotype": "embryonic lethality",
                        "mpClass": "mortality/aging",
                        "mpId": "SYNTH:MP_1",
                        "alleleZygosity": "homozygous",
                        "models": 1,
                        "publications": 1,
                    },
                    {
                        "id": "SYNTH:MGI_2",
                        "phenotype": "abnormal heart rate",
                        "mpClass": "cardiovascular system",
                        "mpId": "SYNTH:MP_2",
                        "alleleZygosity": "heterozygous",
                        "models": 2,
                        "publications": 2,
                    },
                ],
                "baselineExpression": [
                    {"id": "SYNTH:EXPR_1", "tissue": "left ventricle myocardium", "organ": "heart", "uberon": "UBERON_0006566", "tpm": 12.4},
                    {"id": "SYNTH:EXPR_2", "tissue": "liver", "organ": "liver", "uberon": "UBERON_0002107", "tpm": 0.14},
                    {"id": "SYNTH:EXPR_3", "tissue": "skin", "organ": "skin", "uberon": "UBERON_0002097", "tpm": 30.0},
                ],
                "safetyLiabilities": [
                    {
                        "datasource": "SYNTH:literature_row",
                        "event": "prolonged QT interval",
                        "eventId": "HP_0001657",
                        "direction": "Inhibition/Decrease/Downregulation",
                        "tissue": "cardiovascular system",
                        "organ": "cardiovascular",
                    },
                ],
                "isEssential": [False],
            },
        }
    return {
        "pin": PIN_OT,
        "release": "26.09",
        "released": "2026-09",
        "total_rows": 38,
        "blocks": {
            "geneticConstraint": [{"constraintType": "lof", "oeUpper": 0.9}],
            "mousePhenotypes": [],
            "baselineExpression": [{"id": "SYNTH:EXPR_9", "tissue": "left ventricle myocardium", "organ": "heart", "uberon": "UBERON_0006566", "tpm": 0.2}],
            "safetyLiabilities": [],
            "isEssential": [False],
        },
    }


def _clingen_body(name: str) -> dict[str, Any]:
    if name == "GENE_C":
        rows = [{"hgnc": "SYNTH:HGNC_C", "hi_score": 3, "ts_score": 2, "hi_disease_label": "synthetic disease 1", "ts_disease_id": "SYNTH:DIS_TS"}]
    else:
        rows = []
    return {"pin": "ClinGen gene curation list dated 2026-12-23 (SYNTHETIC pin)", "released": "2026-12-23", "total_rows": len(rows), "blocks": {"dosage": rows}}


def _gwas_body(name: str) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    if name == "GENE_C":  # none qualifies: one inside the gene below the threshold, one far outside the gene
        rows = [
            {"variant": "SYNTH:VAR_1", "trait": "synthetic trait one", "pos": 105_000, "mlogp": 6.1, "consequence": "coding", "effect": "decrease"},
            {"variant": "SYNTH:VAR_2", "trait": "synthetic trait two", "pos": 190_000, "mlogp": 9.0, "consequence": "non_coding"},
            {"variant": "SYNTH:VAR_3", "trait": "synthetic trait three", "pos": 110_000, "mlogp": 7.29, "consequence": "non_coding"},
        ]
    return {
        "pin": "GWAS Catalog read 2026-12-23 (SYNTHETIC pin)",
        "released": "2026-12-23",
        "total_rows": 12 if name == "GENE_C" else 0,
        "context": dict(_GWAS_REGION),
        "blocks": {"associations": rows},
    }


def _finngen_body(name: str) -> dict[str, Any]:
    rows = [{"variant": "SYNTH:VAR_7", "trait": "synthetic endpoint A", "pos": 130_000, "mlogp": 8.0, "consequence": "non_coding"}]
    return {
        "pin": "FinnGen release 12 (SYNTHETIC pin)",
        "released": "2026-05",
        "total_rows": 2470,
        "context": dict(_GWAS_REGION),
        "blocks": {"associations": rows},
    }


def _label_body() -> dict[str, Any]:
    row = {
        "set_id": "SYNTH:SET_1",
        "effective_time": "2026-03-30",
        "version": "3",
        "boxed_warning_heading": "RISK OF SYNTHETIC ORGAN INJURY",
        "contraindication_headings": [],
    }
    return {
        "pin": "openFDA label endpoint, last_updated 2026-12-23 (SYNTHETIC pin)",
        "released": "2026-12-23",
        "total_rows": 1,
        "join": "exact_id",
        "blocks": {"labels": [row]},
    }


def _drugsfda_body() -> dict[str, Any]:
    dates = ["2019-01-10", "2020-02-11", "2021-03-12", "2022-04-13", "2023-05-14", "2024-06-15", "2025-07-16"]
    rows = [{"application_number": "SYNTH:NDA000001", "class_code": "REMS", "date": d} for d in dates]
    return {
        "pin": "openFDA drugsfda endpoint, last_updated 2026-12-22 (SYNTHETIC pin)",
        "released": "2026-12-22",
        "total_rows": 1,
        "join": "exact_id",
        "blocks": {"submissions": rows},
    }


def _faers_body() -> dict[str, Any]:
    rows = [
        {"term": "diarrhoea", "count": 1100},
        {"term": "nausea", "count": 900},
        {"term": "alanine aminotransferase increased", "count": 9},
        {"term": "rash", "count": 2},
    ]
    return {
        "pin": "openFDA event endpoint, last_updated 2026-10-28 (SYNTHETIC pin)",
        "released": "2026-10-28",
        "total_rows": 4000,
        "join": "name_only",
        "context": {"window_end": "2026-10-28"},
        "blocks": {"reactions": rows},
    }


def _ot_drug_body() -> dict[str, Any]:
    ae = {
        "criticalValue": 7.3,
        "rows": [{"name": "alanine aminotransferase increased", "count": 9, "logLR": 23.4}, {"name": "diarrhoea", "count": 1100, "logLR": 3.1}],
    }
    return {"pin": PIN_OT, "release": "26.09", "released": "2026-09", "total_rows": 24, "join": "exact_id", "blocks": {"adverseEvents": ae}}


def _ctgov_body() -> dict[str, Any]:
    studies = [
        {"nctId": "SYNTH:NCT_A", "overallStatus": "TERMINATED", "whyStopped": "Liver enzyme elevations in two participants", "statusVerifiedDate": "2019-05"},
        {"nctId": "SYNTH:NCT_B", "overallStatus": "COMPLETED", "statusVerifiedDate": "2018-11"},
        {"nctId": "SYNTH:NCT_C", "overallStatus": "WITHDRAWN", "whyStopped": "Sponsor decision", "statusVerifiedDate": "2017-02"},
    ]
    return {
        "pin": "ClinicalTrials.gov records read 2026-12-23 (SYNTHETIC pin)",
        "released": "2026-12-23",
        "total_rows": 3,
        "join": "name_only",
        "blocks": {"studies": studies},
    }


# subject name -> source key -> (HTTP status, body or None for an empty body)
def worked_example_bodies() -> dict[tuple[str, str], tuple[int, Optional[dict[str, Any]]]]:
    """The answers for GENE_C, SYNTHAMIDE and GENE_D. FinnGen answers HTTP 503 for GENE_C, so that row is a typed error."""
    out: dict[tuple[str, str], tuple[int, Optional[dict[str, Any]]]] = {}
    for gene in ("GENE_C", "GENE_D"):
        out[(gene, "ot_target")] = (200, _ot_target_body(gene))
        out[(gene, "clingen")] = (200, _clingen_body(gene))
        out[(gene, "gwas")] = (200, _gwas_body(gene))
        out[(gene, "finngen")] = (503, None) if gene == "GENE_C" else (200, _finngen_body(gene))
    out[("SYNTHAMIDE", "fda_label")] = (200, _label_body())
    out[("SYNTHAMIDE", "drugsfda")] = (200, _drugsfda_body())
    out[("SYNTHAMIDE", "faers")] = (200, _faers_body())
    out[("SYNTHAMIDE", "ot_drug")] = (200, _ot_drug_body())
    out[("SYNTHAMIDE", "ctgov")] = (200, _ctgov_body())
    return out


def fixture_for(inp: S14Input, subject_name: str, key: str, status: int, body: Optional[dict[str, Any]], *, as_of: Optional[str] = None) -> Fixture:
    """One SYNTHETIC fixture whose request is the one the adapter builds for this subject and source."""
    subject = next(s for s in inp.subjects if s.name == subject_name)
    spec = SOURCES[key]
    request = SafetySourceAdapter(spec).build_request(subject=subject, as_of=as_of if as_of is not None else inp.as_of)
    payload = compact_json_bytes(body) if body is not None else b""
    slug = re.sub(r"[^a-z0-9]+", "_", subject_name.lower()).strip("_")
    header = {
        "note": "SYNTHETIC, not a real person or a real record. Invented identifiers and numbers for contract testing; no live response was read.",
        "plan_sections": ["S14 3", "S14 4", "S14_examples/S14_worked_example.synthetic.json"],
        "unverified_fields": [
            "envelope: pin, released, release, total_rows, join, state, context",
            f"blocks: {', '.join(spec.blocks)} (field names beyond the ones the specification names)",
        ],
    }
    response = Response(status, (("content-type", "application/json"),) if body is not None else (), payload)
    return Fixture(SYNTHETIC, f"s14_{key}_{slug}", spec.adapter_name, request, response, header)


def build_worked_example_fixtures(inp: S14Input) -> list[Fixture]:
    """All fixtures of the worked example, in a fixed order."""
    return [fixture_for(inp, name, key, status, body) for (name, key), (status, body) in sorted(worked_example_bodies().items())]


def write_fixtures(inp: S14Input, directory: Path) -> list[Path]:
    """Write the worked-example fixtures under `directory/synthetic/` (overwriting): the folder and file-name rules are the connectors' own."""
    paths: list[Path] = []
    for fixture in build_worked_example_fixtures(inp):
        path = directory / "synthetic" / f"SYNTHETIC_{fixture.fixture_id}.json"
        write_fixture(path, fixture, overwrite=True)
        paths.append(path)
    return paths


def load_example_input(path: Path) -> S14Input:
    """Read an example input file: it must open with the SYNTHETIC header line, which is dropped before validation."""
    data = json.loads(path.read_text(encoding="utf-8"))
    header = data.pop("header", "")
    if not isinstance(header, str) or not header.startswith("SYNTHETIC, not a real person"):
        raise ValueError("an example input must start with the header SYNTHETIC, not a real person")
    return S14Input.model_validate(data)
