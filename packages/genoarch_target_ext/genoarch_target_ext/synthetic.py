"""SYNTHETIC replay fixtures for the retrieval client: invented identifiers, a repeating invented sequence, no real record. Tests and the worked example only.

The accession `P0SYN1` and the structure ids `0SYN`, `0SYM`, `0SYZ` follow the style of the spec's synthetic examples (a leading 0 is not a real id).
The response bodies use this package's reading of the service shapes (UNVERIFIED), so passing them proves the parser, not the service.
"""

from __future__ import annotations

from typing import Any

from genoarch_connectors.adapters.uniprot import UniProtEntry
from genoarch_connectors.fixtures_io import SYNTHETIC, Fixture
from genoarch_connectors.wire import Request, Response, canonical_json_bytes

from .retrieval import UNIPROT_FIELDS, AlphaFoldPrediction, RcsbEntry, SiftsBestStructures

ACCESSION = "P0SYN1"
SEQUENCE = "MSTNPKQRAEGDVLIHFYWCMSTNPKQRAEGDVLIHFYWC"  # 40 invented residues
ENTRIES = {
    "0SYN": {
        "chain": "A",
        "method": "X-RAY DIFFRACTION",
        "resolution": 1.8,
        "start": 1,
        "end": 40,
        "coverage": 1.0,
        "released": "2019-05-01",
        "revised": "2020-02-05",
    },
    "0SYM": {
        "chain": "A",
        "method": "X-RAY DIFFRACTION",
        "resolution": 3.1,
        "start": 10,
        "end": 40,
        "coverage": 0.75,
        "released": "2021-03-10",
        "revised": None,
    },
    "0SYZ": {
        "chain": "A",
        "method": "ELECTRON MICROSCOPY",
        "resolution": 2.9,
        "start": 1,
        "end": 30,
        "coverage": 0.75,
        "released": "2024-09-18",
        "revised": None,
    },
}


def _fixture(adapter_name: str, fixture_id: str, request: Request, status: int, payload: Any) -> Fixture:
    response = Response(status, (("content-type", "application/json"),), canonical_json_bytes(payload))
    return Fixture(SYNTHETIC, fixture_id, adapter_name, request, response, {"plan_section": "S10 3", "unverified_fields": ["every response key"]})


def uniprot_body(accession: str = ACCESSION) -> dict[str, Any]:
    return {
        "primaryAccession": accession,
        "uniProtkbId": "SYN1_SYNTH",
        "genes": [{"geneName": {"value": "GENE_A"}}],
        "organism": {"taxonId": 9606},
        "sequence": {"value": SEQUENCE, "length": len(SEQUENCE)},
        "features": [
            {"type": "Binding site", "location": {"start": {"value": 12}, "end": {"value": 13}}, "description": "synthetic ligand site"},
            {"type": "Active site", "location": {"start": {"value": 20}, "end": {"value": 20}}, "description": "synthetic"},
            {"type": "Domain", "location": {"start": {"value": 1}, "end": {"value": 30}}, "description": "synthetic domain"},
        ],
    }


def fixture_set(
    accession: str = ACCESSION, *, sifts_status: int = 200, rcsb_status: int = 200, afdb_status: int = 200, afdb_created: str = "2022-06-01T00:00:00Z"
) -> list[Fixture]:
    """One complete SYNTHETIC exchange set for an accession. A non-200 status makes that source answer with that status."""
    out = [
        _fixture(
            "uniprot.entry", "SYNTHETIC_uniprot_p0syn1", UniProtEntry().build_request(accession=accession, fields=UNIPROT_FIELDS), 200, uniprot_body(accession)
        )
    ]
    rows = [
        {
            "pdb_id": pid,
            "chain_id": e["chain"],
            "experimental_method": e["method"],
            "resolution": e["resolution"],
            "unp_start": e["start"],
            "unp_end": e["end"],
            "coverage": e["coverage"],
        }
        for pid, e in ENTRIES.items()
    ]
    out.append(
        _fixture("sifts.best_structures", "SYNTHETIC_sifts_p0syn1", SiftsBestStructures().build_request(accession=accession), sifts_status, {accession: rows})
    )
    for pid, e in ENTRIES.items():
        body = {
            "rcsb_accession_info": {
                "initial_release_date": e["released"] + "T00:00:00+0000",
                **({"revision_date": e["revised"] + "T00:00:00+0000"} if e["revised"] else {}),
            },
            "exptl": [{"method": e["method"]}],
            "rcsb_entry_info": {"resolution_combined": [e["resolution"]]},
        }
        out.append(_fixture("rcsb.entry", f"SYNTHETIC_rcsb_{pid.lower()}", RcsbEntry().build_request(entry_id=pid), rcsb_status, body))
    model = [
        {
            "latest_version": 6,
            "all_versions": [1, 2, 3, 4, 5, 6],
            "model_created_date": afdb_created,
            "uniprot_start": 1,
            "uniprot_end": 40,
            "cif_url": "https://alphafold.ebi.ac.uk/files/SYNTHETIC-P0SYN1-model.cif",
        }
    ]
    out.append(_fixture("afdb.prediction", "SYNTHETIC_afdb_p0syn1", AlphaFoldPrediction().build_request(accession=accession), afdb_status, model))
    return out
