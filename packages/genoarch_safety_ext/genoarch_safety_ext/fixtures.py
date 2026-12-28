"""SYNTHETIC inputs, tables and replay fixtures for the worked example of this package.

Everything here is invented for contract testing: invented genes (GENE_C, GENE_D, GENE_E, and GENE_P, which only stands in a table for the pattern that
S14 3 describes), an invented compound (SYNTHAMIDE), invented identifiers and numbers. No live response was read for any source, so the envelope and block
field names are this package's own (UNVERIFIED), except the names that S14 gives. The base bodies come from `genoarch_safety.fixtures`; this module adds
the GENE_E answers, a longer trial list, the DailyMed history answers and a raw-search label answer. Files are generated, never edited by hand: a test
regenerates them and compares the bytes.
"""

from __future__ import annotations

import copy
import dataclasses
import json
import re
from pathlib import Path
from typing import Any, Optional

from genoarch_connectors.fixtures_io import SYNTHETIC, Fixture, write_fixture
from genoarch_connectors.wire import Response, compact_json_bytes
from genoarch_safety import S14Input
from genoarch_safety.fixtures import fixture_for, worked_example_bodies
from genoarch_safety.sources import SafetySourceAdapter

from .defaults import SYNTHETIC_NOTICE
from .labelhistory import DailyMedHistoryAdapter
from .sources_ext import FDA_LABEL_RAW

Body = tuple[int, Optional[dict[str, Any]]]
REGION = {"gene_start": 100_000, "gene_end": 120_000}
HISTORY_SET_ID = "SYNTH:SET_1"
HISTORY_DATES = ("2019-06-01", "2021-02-15", "2023-09-30", "2026-03-30")


def example_input_dict() -> dict[str, Any]:
    """The input of the worked example: four subjects, all invented."""
    return {
        "synthetic_notice": SYNTHETIC_NOTICE,
        "case_id": "SYNTH-CASE-0070",
        "as_of": None,
        "params": {
            "loeuf_tolerance_min": 0.6,
            "expr_min_tpm": 1.0,
            "phewas_mlogp_min": 7.3,
            "faers_min_reports": 3,
            "vital_panel": "v1",
            "share_alike_panel": False,
            "include_trials": True,
        },
        "subjects": [
            {"kind": "target", "gene": {"ensembl": "SYNTH:GENE_C", "symbol": "GENE_C"}, "direction": "decrease"},
            {"kind": "target", "gene": {"ensembl": "SYNTH:GENE_E", "symbol": "GENE_E"}, "direction": "decrease"},
            {
                "kind": "compound",
                "compound": {"names": ["SYNTHAMIDE"], "chembl_id": "SYNTH:CMPD_X", "application_numbers": ["SYNTH:NDA000001"], "role": "repurposing"},
            },
            {"kind": "target", "gene": {"ensembl": "SYNTH:GENE_D", "symbol": "GENE_D"}, "direction": "undetermined"},
        ],
    }


def load_input(path: Path) -> S14Input:
    """Read an example input: it must carry `synthetic_notice` with the exact text, which is dropped before validation."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.pop("synthetic_notice", None) != SYNTHETIC_NOTICE:
        raise ValueError("an example input must carry synthetic_notice: " + SYNTHETIC_NOTICE)
    return S14Input.model_validate(data)


def clingen_table_text() -> str:
    """The SYNTHETIC ClinGen-style table. GENE_P stands in for the pattern of S14 3 (a triplosensitivity score of 0 beside a disease id)."""
    rows = (
        ("gene_symbol", "hgnc_id", "hi_score", "ts_score", "hi_disease_label", "ts_disease_id"),
        ("GENE_C", "SYNTH:HGNC_C", "3", "2", "synthetic disease 1", "SYNTH:DIS_TS"),
        ("GENE_E", "SYNTH:HGNC_E", "30", "0", "", "SYNTH:DIS_TS_E"),
        ("GENE_P", "SYNTH:HGNC_P", "0", "0", "", "SYNTH:DIS_TS_P"),
    )
    return "\n".join([SYNTHETIC_NOTICE, "#header_date: 2026-12-23", *("\t".join(r) for r in rows)]) + "\n"


def organ_table_dict() -> dict[str, Any]:
    return {"synthetic_notice": SYNTHETIC_NOTICE, "pairs": {"synthetic endpoint B": "liver"}}


def _gene_e_bodies(base: dict[tuple[str, str], Body]) -> dict[tuple[str, str], Body]:
    ot = copy.deepcopy(base[("GENE_D", "ot_target")][1])
    gwas = {
        "pin": "GWAS Catalog read 2026-12-23 (SYNTHETIC pin)",
        "released": "2026-12-23",
        "total_rows": 3,
        "context": dict(REGION),
        "blocks": {
            "associations": [
                {"variant": "SYNTH:VAR_11", "trait": "synthetic endpoint B", "pos": 108_000, "mlogp": 8.4, "consequence": "non_coding"},
                {"variant": "SYNTH:VAR_12", "trait": "synthetic endpoint C", "pos": 135_000, "mlogp": 9.1, "consequence": "non_coding"},
                {"variant": "SYNTH:VAR_13", "trait": "synthetic endpoint D", "pos": 111_000, "mlogp": 5.0, "consequence": "coding", "effect": "decrease"},
            ]
        },
    }
    finngen = {
        "pin": "FinnGen release 12 (SYNTHETIC pin)",
        "released": "2026-05",
        "total_rows": 2470,
        "context": dict(REGION),
        "blocks": {"associations": [{"variant": "SYNTH:VAR_14", "trait": "synthetic endpoint B", "pos": 109_500, "mlogp": 7.9, "consequence": "non_coding"}]},
    }
    return {("GENE_E", "ot_target"): (200, ot), ("GENE_E", "gwas"): (200, gwas), ("GENE_E", "finngen"): (200, finngen)}


def _trials_body() -> dict[str, Any]:
    studies = [
        {"nctId": "SYNTH:NCT_A", "overallStatus": "TERMINATED", "whyStopped": "Liver enzyme elevations in two participants", "statusVerifiedDate": "2019-05"},
        {"nctId": "SYNTH:NCT_B", "overallStatus": "COMPLETED", "statusVerifiedDate": "2018-11"},
        {"nctId": "SYNTH:NCT_C", "overallStatus": "WITHDRAWN", "whyStopped": "Sponsor decision", "statusVerifiedDate": "2017-02"},
        {"nctId": "SYNTH:NCT_D", "overallStatus": "SUSPENDED", "statusVerifiedDate": "2021-03"},
        {"nctId": "SYNTH:NCT_E", "overallStatus": "TERMINATED", "whyStopped": "Study drug supply could not be secured", "statusVerifiedDate": "2020-07"},
    ]
    return {
        "pin": "ClinicalTrials.gov records read 2026-12-23 (SYNTHETIC pin)",
        "released": "2026-12-23",
        "total_rows": 5,
        "join": "name_only",
        "blocks": {"studies": studies},
    }


def example_bodies() -> dict[tuple[str, str], Body]:
    """(subject name, source key) -> (HTTP status, body) for the four subjects of the example."""
    bodies = copy.deepcopy(worked_example_bodies())
    bodies.update(_gene_e_bodies(bodies))
    bodies[("SYNTHAMIDE", "ctgov")] = (200, _trials_body())
    return bodies


def history_body(dates: tuple[str, ...] = HISTORY_DATES) -> dict[str, Any]:
    rows = [{"version": number, "effective_time": when} for number, when in enumerate(dates, start=1)]
    return {"pin": "DailyMed history read 2026-12-23 (SYNTHETIC pin)", "released": "2026-12-23", "blocks": {"history": rows}}


def _header(plan_sections: list[str], unverified: list[str]) -> dict[str, Any]:
    return {
        "note": "SYNTHETIC, not a real person or a real record. Invented identifiers and numbers for contract testing; no live response was read.",
        "plan_sections": plan_sections,
        "unverified_fields": unverified,
    }


def history_fixture(set_id: str, status: int, body: Optional[dict[str, Any]]) -> Fixture:
    adapter = DailyMedHistoryAdapter()
    request = adapter.build_request(set_id=set_id)
    payload = compact_json_bytes(body) if body is not None else b""
    slug = re.sub(r"[^a-z0-9]+", "_", set_id.lower()).strip("_")
    response = Response(status, (("content-type", "application/json"),) if body is not None else (), payload)
    header = _header(["S14 3", "S14 6"], ["envelope: pin, released, blocks", "block: history rows of version and effective_time"])
    return Fixture(SYNTHETIC, f"s14_dailymed_{slug}", adapter.name, request, response, header)


def raw_label_fixture(inp: S14Input, subject_name: str, status: int, body: Optional[dict[str, Any]], *, as_of: Optional[str] = None) -> Fixture:
    """The raw-search answer for a compound subject: the request is the one the label spec of this package builds."""
    subject = next(s for s in inp.subjects if s.name == subject_name)
    adapter = SafetySourceAdapter(FDA_LABEL_RAW)
    request = adapter.build_request(subject=subject, as_of=as_of if as_of is not None else inp.as_of)
    payload = compact_json_bytes(body) if body is not None else b""
    slug = re.sub(r"[^a-z0-9]+", "_", subject_name.lower()).strip("_")
    response = Response(status, (("content-type", "application/json"),) if body is not None else (), payload)
    header = _header(["S14 3", "S14 7"], ["the raw-search request parameters", "envelope: pin, released, join, blocks"])
    return Fixture(SYNTHETIC, f"s14_fda_label_raw_{slug}", adapter.name, request, response, header)


def build_fixtures(inp: S14Input) -> list[Fixture]:
    """All fixtures of the worked example, in a fixed order."""
    names = {s.name for s in inp.subjects}
    out = [fixture_for(inp, name, key, status, body) for (name, key), (status, body) in sorted(example_bodies().items()) if name in names]
    if "SYNTHAMIDE" in names:
        out.append(history_fixture(HISTORY_SET_ID, 200, history_body()))
    # every fixture file carries the notice as a top-level field of its own, beside the note of the base format
    return [dataclasses.replace(f, header={**f.header, "synthetic_notice": SYNTHETIC_NOTICE}) for f in out]


def write_fixtures(inp: S14Input, directory: Path) -> list[Path]:
    """Write the fixtures under `directory/synthetic/` (overwriting)."""
    paths: list[Path] = []
    for fixture in build_fixtures(inp):
        path = directory / "synthetic" / f"SYNTHETIC_{fixture.fixture_id}.json"
        write_fixture(path, fixture, overwrite=True)
        paths.append(path)
    return paths


def example_files() -> dict[str, str]:
    """The text of the three example files, by file name (relative to `examples/`)."""
    return {
        "s14_ext_input.synthetic.json": json.dumps(example_input_dict(), indent=2, ensure_ascii=False) + "\n",
        "clingen_table.synthetic.tsv": clingen_table_text(),
        "organ_table.synthetic.json": json.dumps(organ_table_dict(), indent=2, ensure_ascii=False) + "\n",
    }


def write_examples(directory: Path) -> list[Path]:
    """Write the example input, the two tables and the replay fixtures under `directory` (overwriting)."""
    paths: list[Path] = []
    for name, text in example_files().items():
        path = directory / name
        path.write_text(text, encoding="utf-8")
        paths.append(path)
    inp = S14Input.model_validate({k: v for k, v in example_input_dict().items() if k != "synthetic_notice"})
    return paths + write_fixtures(inp, directory / "fixtures")
