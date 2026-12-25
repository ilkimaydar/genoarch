"""Builds the worked example of this package. SYNTHETIC, not a real person: every id, gene, disease, date and count is invented.

Run from the package folder:  python examples/build_example.py   (rewrites the files below; a test checks that the committed files equal this output).

Files written to examples/:
  frequency_synthetic.tsv, gene_annotation_synthetic.tsv, mitomap_status_synthetic.tsv   fixture tables, first line `SYNTHETIC, not a real person`
  synthetic_case.json          the input of the case, with the top-level key `synthetic_notice`
  synthetic_case.golden.json   the output, byte-stable

Nothing here opens a connection: the literature clients run over a replay transport of SYNTHETIC fixtures, and the clock and the sleep are fakes.
"""

from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

HEADER = "SYNTHETIC, not a real person"
HERE = Path(__file__).resolve().parent
PACKAGE = HERE.parent
PACKAGES = PACKAGE.parent
SIBLINGS = (
    "genoarch_schema",
    "genoarch_prov",
    "genoarch_interop",
    "genoarch_resources",
    "genoarch_connectors",
    "genoarch_mito_validity",
    "genoarch_svcnv",
    "genoarch_evidence",
    "genoarch_target",
    "genoarch_curation",
    "genoarch_reconcile",
    "genoarch_phenotyping",
    "genoarch_dag",
)
for _directory in [str(PACKAGES / name) for name in reversed(SIBLINGS)] + [str(PACKAGES.parent / "core"), str(PACKAGE)]:
    if _directory not in sys.path:
        sys.path.insert(0, _directory)

import genoarch_mito_validity_ext as ext  # noqa: E402
from genoarch_connectors import EuropePmcSearch  # noqa: E402
from genoarch_mito_validity import ArchivedTable, GenCCRow, PinInfo, S4dInput, SourceQuery, run_4d  # noqa: E402
from genoarch_mito_validity_ext.clients import CrossrefWorks  # noqa: E402

NOW = datetime(2025, 1, 15, 12, 0, 0, tzinfo=timezone.utc)


def sha(label: str) -> str:
    """A stand-in file digest: the SHA-256 of a label, so the example holds no real file hash."""
    return hashlib.sha256(label.encode("utf-8")).hexdigest()


def tables() -> Dict[str, str]:
    """The three fixture tables, each starting with the SYNTHETIC header line."""
    freq = [HEADER, "variant_id\tac", "MT-3500-A-G\t1", "MT-5300-C-T\t0", "MT-4100-T-C\t700"]
    annotation = [HEADER, "name\tstart\tend\tkind", "SYN_G1\t3000\t3900\tprotein", "SYN_G2\t5200\t6100\tprotein", "SYN_G3\t16000\t200\ttRNA"]
    status = [HEADER, "gene\tstatus", "SYN_G1\tconfirmed", "SYN_G2\treported"]
    return {
        "frequency_synthetic.tsv": "\n".join(freq) + "\n",
        "gene_annotation_synthetic.tsv": "\n".join(annotation) + "\n",
        "mitomap_status_synthetic.tsv": "\n".join(status) + "\n",
    }


def gencc_rows() -> List[Dict[str, Any]]:
    """Invented GenCC-shaped rows: a conflict, a plain tier, an ungraded gene, genes for the level flags and one held only by a restricted submitter."""

    def row(gene: str, disease: str, moi: str, submitter: str, term: str, evaluated: str) -> Dict[str, Any]:
        return {"gene": gene, "disease": disease, "moi": moi, "submitter": submitter, "term": term, "evaluated": evaluated, "pmids": []}

    return [
        row("GENE_A", "DIS_1", "AD", "S1", "Strong", "2023-03-01"),
        row("GENE_A", "DIS_1", "AD", "S2", "Limited", "2024-05-20"),
        row("GENE_B", "DIS_2", "AR", "S1", "Moderate", "2022-06-10"),
        row("GENE_D", "DIS_4", "AD", "S1", "Supportive", "2021-02-01"),
        row("GENE_X1", "DIS_5", "AD", "S1", "Moderate", "2022-01-01"),
        row("GENE_X1", "DIS_6", "AR", "S2", "Limited", "2022-01-01"),
        row("GENE_E", "DIS_9", "AD", "SYN_PANELAPP_LIKE", "Strong", "2023-01-01"),
    ]


def literature() -> List[Dict[str, Any]]:
    """Four invented Europe PMC records of one invented gene, and the Crossref notices of three of them."""
    return [
        {
            "pmid": "9000001",
            "doi": "10.9999/syn.001",
            "first": "2019-05-01",
            "oa": "Y",
            "type": "case reports",
            "notices": [("retraction", "Retraction", "2022-03-01")],
        },
        {
            "pmid": "9000002",
            "doi": "10.9999/syn.002",
            "first": "2020-02-01",
            "oa": "Y",
            "type": "journal article",
            "notices": [("correction", "Correction", "2021-06-01")],
        },
        {"pmid": "9000003", "doi": "10.9999/syn.003", "first": "2021-01-10", "oa": "N", "type": "journal article", "notices": []},
        {"pmid": "9000004", "doi": None, "first": "2018-01-01", "oa": "N", "type": "journal article", "notices": None},
    ]


def build_input() -> Dict[str, Any]:
    """The JSON input of the case."""
    base = json.loads((PACKAGES / "genoarch_mito_validity" / "examples" / "synthetic_case.json").read_text(encoding="utf-8"))["4a"]
    base.pop("frequency", None)
    base["case_id"] = "syn_ext_0001"
    base["params"] = {"spec_id": "mtdna_mseqdr_2020"}
    return {
        "synthetic_notice": HEADER,
        "case_id": "syn_ext_0001",
        "note": "Invented genes, tables, records and notices. Research use only; nothing here is a result about a person.",
        "s4a": base,
        "frequency_n": 56434,
        "combining_table": {
            "ruleset": "toy_synthetic_table",
            "source": "SYNTHETIC: a toy table for the example; it is not the published standard",
            "status": "SYNTHETIC",
            "uncertain_tier": "uncertain",
            "rows": [
                {"tier": "toy_upper", "side": "pathogenic", "all_of": [{"direction": "pathogenic", "strength": "strong", "minimum": 1}]},
                {"tier": "toy_lower", "side": "benign", "all_of": [{"direction": "benign", "strength": "supporting", "minimum": 1}]},
            ],
        },
        "s4c": {
            "genes": ["GENE_A", "GENE_B", "GENE_C", "GENE_D", "GENE_E", "GENE_X1"],
            "rows": gencc_rows(),
            "pin": {"pin": "synthetic_gencc_pin_2025_01", "last_modified": "2025-01-15", "sha256": sha("SYNTHETIC GenCC pin")},
            "archive": {
                "pin_date": "2023-06-01",
                "pin": {"pin": "synthetic_gencc_archive_2023_06", "last_modified": "2023-06-01", "sha256": sha("SYNTHETIC GenCC archive 2023-06")},
                "rows": [r for r in gencc_rows() if r["gene"] in ("GENE_A", "GENE_B") and r["evaluated"] <= "2023-06-01" and r["submitter"] == "S1"],
            },
            "expected_levels": {"GENE_A": [True, True, True], "GENE_B": [False, False, False], "GENE_X1": [True, False, False]},
            "range": ["2020-01-01", "2025-06-01"],
        },
        "s4d": {"gene": "SYN_GENE_A", "as_of": "2025-01-15", "records": literature()},
    }


class FakeClock:
    """A clock that only moves when `sleep` is called, so the example never waits."""

    def __init__(self) -> None:
        self.now = 1000.0
        self.slept: List[float] = []

    def read(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(round(seconds, 3))
        self.now += seconds


def literature_replay(records: List[Dict[str, Any]], gene: str):
    """A replay transport holding one Europe PMC page and the Crossref answers, all SYNTHETIC fixtures."""
    query = ext.europe_pmc_query(SourceQuery(gene=gene, variant=None, text="", egress="E1"))
    page = {
        "hitCount": len(records),
        "resultList": {
            "result": [
                {
                    "id": r["pmid"],
                    "source": "MED",
                    "pmid": r["pmid"],
                    "doi": r["doi"] or "",
                    "title": f"SYNTHETIC title {n} about {gene}",
                    "firstIndexDate": r["first"],
                    "firstPublicationDate": r["first"],
                    "isOpenAccess": r["oa"],
                    "pubType": r["type"],
                }
                for n, r in enumerate(records, start=1)
            ]
        },
    }
    entries: List[Tuple[str, Any, int, Any]] = [
        ("europepmc.search", EuropePmcSearch().build_request(query=query, page_size=100, result_type="lite", cursor_mark="*"), 200, page)
    ]
    for r in records:
        if r["doi"] is None or r["notices"] is None:
            continue
        updated = [
            {"type": kind, "label": label, "source": "publisher", "updated": {"date-parts": [[int(d[:4]), int(d[5:7]), int(d[8:10])]]}}
            for kind, label, d in r["notices"]
        ]
        body = {"message": {"DOI": r["doi"], "updated-by": updated}} if updated else {"message": {"DOI": r["doi"]}}
        entries.append(("crossref.works", CrossrefWorks().build_request(doi=r["doi"]), 200, body))
    return ext.synthetic_replay(entries)


def run_case(case: Dict[str, Any], files: Dict[str, str]) -> Dict[str, Any]:
    """The whole case under the recorded defaults, as a plain dictionary. The same inputs always give the same dictionary."""
    settings = ext.DEFAULT_SETTINGS
    out: Dict[str, Any] = {"synthetic_notice": HEADER, "case_id": case["case_id"], "notice": ext.NOTICE}

    # SB3-04: pinned tables.
    frequency, fpin = ext.read_frequency_tsv(files["frequency_synthetic.tsv"], n=case["frequency_n"], release="synthetic-1", released_at="2025-01-01")
    spans, apin = ext.read_gene_annotation_tsv(files["gene_annotation_synthetic.tsv"], release="synthetic-1", released_at="2025-01-01")
    status, spin = ext.read_mitomap_status_tsv(files["mitomap_status_synthetic.tsv"], release="synthetic-1", released_at="2025-01-01")
    out["pins"] = [
        {
            "name": p.name,
            "rows": p.rows,
            "digest": p.digest,
            "licence": f"{p.licence_class}/{p.licence_status}",
            "synthetic": p.synthetic,
            "asof": ext.pin_asof(p, "2025-01-15"),
        }
        for p in (fpin, apin, spin)
    ]
    out["annotation_problems"] = ext.check_rcrs_annotation(spans)
    out["mitomap_beside"] = [r.model_dump() for r in ext.mitomap_beside(["SYN_G1", "SYN_G2", "SYN_G3"], status)]

    # SB3-05: the S04 hook under the default (no frequency source), and the setting that changes it.
    default = ext.run_4a_default(case["s4a"], settings, frequency=frequency)
    other = ext.run_4a_default(case["s4a"], settings.model_copy(update={"freq_source": "gnomad_v3.1"}), frequency=frequency)
    table = ext.CombiningTable.model_validate(case["combining_table"])
    out["s4a"] = {
        "verdict": default.base.verdict,
        "output_digest": default.output_digest,
        "request_variants": [v.id for v in default.request.variants],
        "forms": [f.code for f in default.forms],
        "assumptions": [a.model_dump() for a in default.assumptions],
        "digest_under_gnomad_setting": other.output_digest,
        "classified_with_toy_table": [ext.classify_chrm(v, table).model_dump(mode="json") for v in default.request.variants],
        "without_table": [ext.classify_chrm(v, None).abstention.code for v in default.request.variants[:1]],
    }

    # SB3-08 and SB3-10: the resolver, the consumer views and the checks.
    rows = [GenCCRow(**r) for r in case["s4c"]["rows"]]
    pin = PinInfo(**case["s4c"]["pin"])
    genes = case["s4c"]["genes"]
    result = ext.resolve_validity(genes, rows, pin, settings=settings)
    closed = ext.resolve_validity(genes, rows, pin, settings=settings.model_copy(update={"open_only": False}))
    assert result.base is not None and closed.base is not None
    out["s4c"] = {
        "verdict": result.verdict,
        "output_digest": result.output_digest,
        "open_only": result.open_only.model_dump(),
        "genes": [
            {
                "hgnc": g.hgnc,
                "state": g.s04_flag.state,
                "headline": ext.flag_display(g).headline_shown,
                "gate_hint": g.gate_hint,
                "hold_on_unknown_hint": ext.gate_hint(g, settings.model_copy(update={"gate_mapping": "hold_on_unknown"})).hint,
            }
            for g in result.base.genes
        ],
        "gene_e_without_open_only": [g.s04_flag.state for g in closed.base.genes if g.hgnc == "GENE_E"],
        "empty_table": [a.code for a in ext.resolve_validity(genes, [], pin).abstentions],
    }
    dates = ext.spread_dates(case["s4c"]["range"][0], case["s4c"]["range"][1], 20)
    archive = ArchivedTable(
        pin_date=case["s4c"]["archive"]["pin_date"],
        pin=PinInfo(**case["s4c"]["archive"]["pin"]),
        rows=tuple(GenCCRow(**r) for r in case["s4c"]["archive"]["rows"]),
    )
    checks = ext.run_checks(
        rows,
        pin,
        genes,
        expected_levels={k: tuple(v) for k, v in case["s4c"]["expected_levels"].items()},
        archives=(archive,),
        dates=dates,
        require_hgnc=False,
        settings=settings,
    )
    out["checks"] = ext.render_checks(checks).splitlines()

    # SB3-11 and SB3-14: the literature clients over a replay, then the reader views.
    lit = case["s4d"]
    clock = FakeClock()
    replay = literature_replay(lit["records"], lit["gene"])
    paced = ext.PacedTransport(replay, clock.read, clock.sleep)
    log = ext.RequestLog()
    source = ext.make_literature_source(paced, lambda: NOW, clock.sleep, log=log)
    crossref = ext.CrossrefStatusClient(paced, lambda: NOW, clock.sleep, log)
    data = {"case_id": case["case_id"], "as_of": lit["as_of"], "targets": [{"gene": lit["gene"]}], "params": {"egress": "E1"}, "cgr_ceiling": "E1"}
    output = run_4d(ext.validate_input(S4dInput, data), source, status_lookup=crossref.lookup)
    out["s4d"] = {
        "verdict": output.verdict,
        "output_digest": output.output_digest,
        "statuses": {r.id: r.status for r in output.records},
        "reading_list": [{"id": r.id, "rank": r.rank} for r in output.reading_list],
        "for_s05": [e.id for e in ext.for_s05(output).reading_list],
        "counts_in_s05_view": len(ext.for_s05(output).counts),
        "for_4g_groups": [g.model_dump() for g in ext.for_4g(output).group_counts],
        "for_s08_accepted": list(ext.for_s08(output).accepted),
        "ledger_rows": [r.model_dump() for r in log.rows],
        "requests_sent": len(paced.sent),
        "pauses_seconds": clock.slept,
        "a8_findings": ext.a8_findings(paced.sent),
        "model_attestation": ext.no_model_attestation(),
    }
    return out


def dumps(value: Any) -> str:
    """Stable JSON text: sorted keys, two-space indent, one trailing newline."""
    return json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def main() -> None:
    """Rewrite every file of the example."""
    files = tables()
    for name, text in files.items():
        (HERE / name).write_text(text, encoding="utf-8")
    case = build_input()
    (HERE / "synthetic_case.json").write_text(dumps(case), encoding="utf-8")
    (HERE / "synthetic_case.golden.json").write_text(dumps(run_case(case, files)), encoding="utf-8")


if __name__ == "__main__":
    main()
