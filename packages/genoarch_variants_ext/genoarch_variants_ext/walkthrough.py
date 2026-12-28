"""The worked example: one synthetic case walked through every task of this package.

`build_inputs(folder)` writes the SYNTHETIC input files (the same bytes every time); `run(folder)` reads them back and returns one dictionary, which the
golden file `examples/golden/worked_example.json` holds. All numbers are invented, on invented contigs; nothing here is a real person, gene model or chain.
Text files start with the line `SYNTHETIC, not a real person`; the JSON files carry `synthetic_notice`.
"""

from __future__ import annotations

import hashlib
import json
import random
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Optional

from genoarch_resources import Register
from genoarch_variants import ReferenceSlices

from ._common import dump, with_notice
from .assumptions import DEFAULTS, SYNTHETIC_NOTICE, Assumptions
from .companion import docker_run_argv, route
from .consumers import feeds_s02_from_ledger, next_evidence_from_lenses, s17_coverage_rows, s19_request_code
from .exon_pin import lens_from_named_counts, pin_exon_table, published_bed
from .ingest import ingest
from .ledger import ledger_as_of, link_source, validate_thin_ledger
from .lens import abstentions_from_feeds, gene_level_lenses, transcripts_from_table
from .liftover import lift_variants, parse_chains, select_chain
from .panel import build_panel_report, panel_text, reference_from_slices, simulate_valid_files
from .registry import load_registry, recommend
from .sealed import Cipher, intersect_with_feed, open_sealed, seal

GENES = ("SYN_GENE_A", "SYN_GENE_B", "SYN_GENE_C", "SYN_GENE_D")
EXONS = [
    ("SYN_TX_A.1", "SYN_GENE_A", "+", 1, "chrSYN1", 400, 480, 1100, 3100), ("SYN_TX_A.1", "SYN_GENE_A", "+", 2, "chrSYN1", 1000, 1200, 1100, 3100),
    ("SYN_TX_A.1", "SYN_GENE_A", "+", 3, "chrSYN1", 2000, 2150, 1100, 3100), ("SYN_TX_A.1", "SYN_GENE_A", "+", 4, "chrSYN1", 3000, 3150, 1100, 3100),
    ("SYN_TX_B.1", "SYN_GENE_B", "-", 1, "chrSYN1", 6000, 6120, 5040, 6060), ("SYN_TX_B.1", "SYN_GENE_B", "-", 2, "chrSYN1", 5500, 5600, 5040, 6060),
    ("SYN_TX_B.1", "SYN_GENE_B", "-", 3, "chrSYN1", 5000, 5100, 5040, 6060), ("SYN_TX_C.1", "SYN_GENE_C", "+", 1, "chrSYN2", 1000, 1100, 1000, 1560),
    ("SYN_TX_C.1", "SYN_GENE_C", "+", 2, "chrSYN2", 1500, 1560, 1000, 1560), ("SYN_TX_D.1", "SYN_GENE_D", "+", 1, "chrSYN3", 200, 500, 200, 500),
]  # fmt: skip
THRESHOLD_ROWS = [
    ("chrSYN1", 1100, 1202, "SYN_TX_A.1|2", 102, 102, 90),
    ("chrSYN1", 1998, 2152, "SYN_TX_A.1|3", 154, 140, 100),
    ("chrSYN1", 2998, 3100, "SYN_TX_A.1|4", 60, 0, 0),
    ("chrSYN1", 5998, 6060, "SYN_TX_B.1|1", 62, 62, 62),
    ("chrSYN1", 5498, 5602, "SYN_TX_B.1|2", 104, 104, 100),
    ("chrSYN1", 5040, 5102, "SYN_TX_B.1|3", 62, 50, 12),
    ("chrSYN2", 1000, 1102, "SYN_TX_C.1|1", 102, 102, 102),
    ("chrSYN2", 1498, 1560, "SYN_TX_C.1|2", 62, 62, 62),
]
LEDGER = [
    {
        "analysis_scope": "EXOME_OR_GENOME_WIDE",
        "coverage": "PER_GENE_TABLE",
        "genome_build": "GRCh38",
        "method": "EXOME",
        "report_year": 2019,
        "test_id": "T01",
    },
    {"analysis_scope": "GENE_PANEL", "coverage": "REGION_FILE", "genome_build": "GRCh38", "method": "TARGETED_PANEL", "report_year": 2021, "test_id": "T02"},
    {
        "analysis_scope": "EXOME_OR_GENOME_WIDE",
        "coverage": "REPORT_STATEMENT",
        "genome_build": "GRCh37",
        "method": "EXOME",
        "report_year": 2016,
        "test_id": "T03",
    },
]
STATEMENTS = [{"gene": "SYN_GENE_A", "status": "adequate", "stated_min_depth": 10}, {"gene": "SYN_GENE_C", "status": "not_covered", "stated_min_depth": None}]
REGISTRY = (
    f"{SYNTHETIC_NOTICE}\nregistry_id\tname\tplatforms\tbuilds\tentry_points\tlicence_class\tlink\treleases\tdate_read\n"
    "SYN_PIPELINE_1\tSynthetic pipeline one\tshort_read\tGRCh38\tFASTQ,GVCF\topen\t"
    "https://example.invalid/syn-pipeline-1\tv1|2026-01-10;v2|2026-06-01\t2026-12-01\n"
    "SYN_PIPELINE_2\tSynthetic pipeline two\tshort_read,long_read\tGRCh37,GRCh38\tCRAM_OR_BAM,VCF\topen\t"
    "https://example.invalid/syn-pipeline-2\tv0.9|2025-11-30\t2026-12-01\n"
    "SYN_UNREAD_3\tPlaceholder with no licence read\t-\t-\t-\tunread\thttps://example.invalid/syn-unread-3\t-\t2026-12-01\n"
)
# a toy chain: source contig chrSYN1 (GRCh37) onto target chrSYN1 (GRCh38) with a 5-base gap, and chrSYN2 onto the reverse strand of chrSYN2
CHAIN = f"{SYNTHETIC_NOTICE}\nchain 1000 chrSYN1 200 + 0 120 chrSYN1 300 + 50 170 1\n40 5 0\n75\n\nchain 900 chrSYN2 100 + 0 50 chrSYN2 100 - 0 50 2\n50\n"
LIFT_VARIANTS = [("chrSYN1", 10), ("chrSYN1", 20), ("chrSYN1", 43), ("chrSYN2", 5), ("chrSYN2", 6), ("chrM", 5)]


def _tsv(lines: list[tuple[Any, ...]]) -> str:
    return "".join("\t".join(str(c) for c in row) + "\n" for row in lines)


def _target_bases() -> dict[tuple[str, int], str]:
    """Invented target reference, keyed by contig without the `chr` prefix: SYN1 positions 51..170 and SYN2 positions 51..100, from a seeded generator."""
    rng = random.Random(20261225)
    out = {("SYN1", p): rng.choice("ACGT") for p in range(51, 171)}
    out.update({("SYN2", p): rng.choice("ACGT") for p in range(51, 101)})
    return out


def _lift_input(target: Mapping[tuple[str, int], str]) -> str:
    """Variants whose REF is the target base after the chain (so they lift), one swapped, one over the gap, one on chrM."""
    rows: list[tuple[Any, ...]] = []
    for contig, pos in LIFT_VARIANTS:
        if contig == "chrM":
            rows.append((contig, pos, "A", "C"))
        elif (contig, pos) == ("chrSYN1", 43):
            rows.append((contig, pos, "A", "C"))  # inside the gap of the chain: cannot lift
        elif contig == "chrSYN1":
            base = target[("SYN1", 50 + pos)]
            alt = "A" if base != "A" else "C"
            rows.append((contig, pos, alt, base) if pos == 20 else (contig, pos, base, alt))  # position 20 is swapped on purpose
        else:
            base = target[("SYN2", 101 - pos)]  # reverse strand: source pos p is target position 101 - p, complemented
            comp = {"A": "T", "C": "G", "G": "C", "T": "A"}[base]
            alt = "A" if comp != "A" else "C"
            rows.append((contig, pos, comp, alt))
    return f"{SYNTHETIC_NOTICE}\ncontig\tpos\tref\talt\n" + _tsv(rows)


def _panel_inputs() -> tuple[str, str]:
    """Invented references for three builds on one contig and a common-site table per build."""
    rng = random.Random(77)
    coords = [100 + 7 * i for i in range(450)]
    ref = {b: {p: rng.choice("ACGT") for p in coords} for b in ("GRCh37", "GRCh38", "CHM13")}
    ref_rows = [(b, "chrSYN1", p, ref[b][p]) for b in ref for p in coords]
    sites = [(b, "chrSYN1", p, ref[b][p]) for i, b in enumerate(ref) for j, p in enumerate(coords) if j % 3 == i]
    head = f"{SYNTHETIC_NOTICE}\n"
    return head + "build\tcontig\tpos\tref_base\n" + _tsv(sites), head + "build\tcontig\tstart\tsequence\n" + _tsv(ref_rows)


def build_inputs(folder: Path) -> list[str]:
    """Write the example inputs into `folder` (created if needed) and return the file names, sorted. Same bytes every run."""
    folder.mkdir(parents=True, exist_ok=True)
    exons = f"{SYNTHETIC_NOTICE}\ntranscript\tgene\tstrand\texon_rank\tcontig\tstart\tend\tcds_start\tcds_end\n" + _tsv(EXONS)
    thresholds = f"{SYNTHETIC_NOTICE}\n#chrom\tstart\tend\tregion\t10X\t20X\t30X\n" + _tsv(THRESHOLD_ROWS)
    per_gene = f"{SYNTHETIC_NOTICE}\ngene\tfraction\tthreshold\nSYN_GENE_A\t0.97\t20\nSYN_GENE_B\t1.0\t10\nSYN_GENE_C\t0.0\t20\n"
    data = exons.encode("ascii")
    register = (
        "dataset_id\tname\tkind\tseries\trelease_or_version\trelease_date\tlicence\tlicence_class\tcost\t"
        "commercial_use\tstatus\tverified_on\tverified_by\tgenome_build\tpins\n"
        "SYN-E01\tSYNTHETIC exon table\tdata\tsyn-exons\tsyn-0\t2026-12-25\tSYNTHETIC test asset\tOPEN_CC0\tFREE\tYES\t"
        "VERIFIED_OPEN\t2026-12-25\tSYNTHETIC\tGRCh38\t"
        f"exons.tsv|{hashlib.sha256(data).hexdigest()}|{len(data)}\n"
    )
    sites, reference = _panel_inputs()
    files = {
        "exons.tsv": exons, "register.tsv": register, "thresholds.bed": thresholds, "per_gene_table.tsv": per_gene, "pipeline_registry.tsv": REGISTRY,
        "lift_chain.txt": CHAIN, "lift_variants.tsv": _lift_input(_target_bases()), "panel_sites.tsv": sites, "panel_reference.tsv": reference,
        "statements.json": dump(with_notice({"rows": STATEMENTS})), "ledger.json": dump(with_notice({"rows": LEDGER})),
    }  # fmt: skip
    for name, text in files.items():
        (folder / name).write_text(text, encoding="ascii", newline="\n")
    return sorted(files)


def _slices_of(reference_text: str, build: str) -> ReferenceSlices:
    """The reference slices of one build from the example table (`build contig start sequence`), in the form the IMP22 reader takes."""
    rows = "".join(f"{c}\t{p}\t{s}\n" for b, c, p, s in _read_rows(reference_text)[1:] if b == build)
    return ReferenceSlices.from_text("# " + SYNTHETIC_NOTICE + "\ncontig\tstart\tsequence\n" + rows)


def _read_rows(text: str) -> list[list[str]]:
    return [line.split("\t") for line in text.splitlines() if line.strip() and not line.startswith("SYNTHETIC")]


def run(folder: Path, *, cipher: Optional[Cipher] = None, settings: Assumptions = DEFAULTS) -> dict[str, Any]:
    """Walk the synthetic case through the tasks and return one JSON-ready dictionary (with `synthetic_notice`)."""
    read = lambda name: (folder / name).read_text(encoding="ascii")  # noqa: E731
    ledger = json.loads(read("ledger.json"))["rows"]
    out: dict[str, Any] = {"ledger_errors": validate_thin_ledger(ledger), "settings_labels": settings.labels()}

    registry = load_registry(read("pipeline_registry.tsv"), settings=settings)
    out["registry"] = {
        "short_read_grch38": recommend(registry, platform="short_read", build="GRCh38"),
        "unknown_platform": recommend(registry, platform="unknown"),
    }

    pin = pin_exon_table(Register.from_files([folder / "register.tsv"]), "SYN-E01", folder, "exons.tsv", settings=settings)
    pinned = pin.pinned
    assert pinned is not None, pin.degraded
    seen_t02, _ = ingest("REGION_THRESHOLDS", read("thresholds.bed"), test_id="T02", build="GRCh38")
    seen_t01, _ = ingest("PER_GENE_TABLE", read("per_gene_table.tsv"), test_id="T01")
    seen_t03, _ = ingest("REPORT_STATEMENT", json.loads(read("statements.json")), test_id="T03")
    lenses_t02 = lens_from_named_counts(pinned, seen_t02, GENES)
    transcripts = transcripts_from_table(pinned.table, GENES)
    gene_level = {t: gene_level_lenses(t, [s], GENES, transcripts) for t, s in (("T01", seen_t01), ("T03", seen_t03))}
    lenses = [*lenses_t02, *gene_level["T01"]["lenses"], *gene_level["T03"]["lenses"]]
    feeds = feeds_s02_from_ledger(ledger)
    out["coverage"] = {
        "exon_table_pin": pinned.pin(),
        "feeds_s02": feeds,
        "lenses": sorted(lenses, key=lambda x: (x["test_id"], x["gene"])),
        "link_problems": {s.summary()["test_id"]: link_source(s.summary(), ledger) for s in (seen_t01, seen_t02, seen_t03)},
        "limitations_t03": gene_level["T03"]["limitations"],
        "next_evidence": next_evidence_from_lenses(lenses),
        "next_evidence_when_s19_asked_t03": next_evidence_from_lenses(lenses, s19_requests=[s19_request_code("T03")]),
        "s17_rows": s17_coverage_rows(lenses),
        "sources": [s.summary() for s in (seen_t01, seen_t02, seen_t03)],
        "abstentions": abstentions_from_feeds(feeds, lenses, len(GENES), settings=settings),
        "published_bed_rows": published_bed(pinned).count("\n"),
        "ledger_as_of_2017": ledger_as_of(ledger, 2017)[1],
    }

    chain_text = read("lift_chain.txt")
    target = _target_bases()
    variants = [{"contig": c, "pos": int(p), "ref": r, "alt": a} for c, p, r, a in _read_rows(read("lift_variants.tsv"))[1:]]
    result = lift_variants(
        variants, parse_chains(chain_text), lambda c, p: target.get((c, p)), chain_sha256=hashlib.sha256(chain_text.encode("ascii")).hexdigest(),
        source_build="GRCh37", settings=settings,
    )  # fmt: skip
    keys = ("status", "counts", "rates", "lift", "unlifted", "abstention", "notice")
    out["lift"] = {k: result[k] for k in keys} if "counts" in result else {"status": result["status"], "notice": result["notice"]}
    mappable = [v for v in variants if v["pos"] != 43]  # without the variant inside the chain gap the failure rate falls under the limit
    second = lift_variants(
        mappable, parse_chains(chain_text), lambda c, p: target.get((c, p)), chain_sha256=result["lift"]["chain_sha256"] if result["lift"] else "",
        source_build="GRCh37", settings=settings,
    )  # fmt: skip
    out["lift_without_gap_variant"] = {k: second[k] for k in keys if k in second} | {
        "lifted_ids": [v["new"]["contig"] + ":" + str(v["new"]["pos"]) for v in second["variants"]]
    }
    out["lift_chain_as_of"] = select_chain(
        [{"chain_sha256": "a" * 64, "upstream_date": "2013-01-01"}, {"chain_sha256": "b" * 64, "upstream_date": "2026-12-15"}], "b" * 64, "2020-01-01"
    )

    sites_text, reference_text = read("panel_sites.tsv"), read("panel_reference.tsv")
    slices = {b: _slices_of(reference_text, b) for b in ("GRCh37", "GRCh38", "CHM13")}
    refs = {b: reference_from_slices(s) for b, s in slices.items()}
    built = build_panel_report(sites_text, refs, source="synthetic fixture", settings=settings)
    check = simulate_valid_files(built["panel"], "GRCh38", assay="WGS", n_files=60, hits_per_file=60, eps_true=0.005, seed=3)
    out["panel"] = {k: built[k] for k in ("default_labels", "sites", "size_bytes", "wrong_build_match_rate")} | {
        "self_check": check,
        "text_lines": built["text"].count("\n"),
    }
    assert panel_text(built["panel"]) == built["text"]

    out["companion"] = {
        "wgs": route("WGS", settings=settings),
        "wes": route("WES", settings=settings),
        "argv": docker_run_argv("syn-image", "INPUT_DIR", "OUTPUT_DIR"),
    }
    out["sealed"] = {"status": "not run: no cipher supplied", "default_label": "DEFAULT_ASSUMED:D31"}
    if cipher is not None:
        key = bytes(range(32, 64))
        records = [
            type("V", (), {"id": "SYN1-100-A-C", "contig": "chrSYN1", "calls": {"S1": type("C", (), {"gt": (0, 1), "dp": 30, "gq": 99, "ad": (15, 15)})()}})()
        ]
        bundle = seal(records, {"synthetic": True}, key, cipher, build="GRCh38", settings=settings)
        out["sealed"] = {
            "manifest": bundle["manifest"],
            "matches": intersect_with_feed(open_sealed(bundle, key, cipher, settings=settings), ["SYN1-100-A-C", "SYN9-1-A-C"]),
        }
    return with_notice(out)


__all__ = ["GENES", "build_inputs", "run"]
