"""SYNTHETIC example data for the ingest tasks: raw files in the stand-in formats, and ClinVar exchanges for a replay transport. Every identifier is invented.

The raw files are derived from the R12 replay fixture (`genoarch_landscape.synthetic.replay_fixture`), so a run that ingests them should reproduce the
answers of the R12 worked example (a test compares the two). The formats are stand-ins (UNVERIFIED against the real Orphadata, FDA and article files); each
text file starts with the line `SYNTHETIC, not a real person`, and the JSON input carries the field `synthetic_notice`. Regenerate the files with `python
-m genoarch_landscape_ext.synthetic --out DIR`."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence
from xml.sax.saxutils import escape, quoteattr

from genoarch_connectors import SYNTHETIC, Fixture, NcbiESearch, NcbiESummary, ReplayTransport
from genoarch_connectors.wire import Response
from genoarch_landscape import synthetic as base

from .clinvar import CLINVAR_PAGE, gene_term
from .files import SYNTHETIC_HEADER, with_synthetic_header

NAMES = {
    "SYNTH:ORPHA_1001": "Synthetic vitamin-responsive disorder A",
    "SYNTH:ORPHA_2001": "Synthetic channelopathy B",
    "SYNTH:ORPHA_G200": "Synthetic channelopathy group",
    "SYNTH:ORPHA_M201": "Cardiac complication of synthetic channelopathy B",
    "SYNTH:ORPHA_9001": "Synthetic disorder Z",
}
SYNONYMS = {"SYNTH:ORPHA_2001": ("Synthetic channelopathy type B",)}
RELEASE_FILES = ("raw/orphadata_2026-07.synthetic.xml", "raw/orphadata_2026-12.synthetic.xml")
OOPD_FILE, SEED_FILE, SEED_SECOND_FILE, HELD_OUT_FILE = (
    "raw/oopd_export.synthetic.tsv",
    "raw/treatable_seed.synthetic.tsv",
    "raw/treatable_seed_second_keying.synthetic.tsv",
    "raw/held_out_ids.synthetic.tsv",
)
INPUT_FILE = "input.synthetic.json"
SEED_DETAILS = {
    "SYNTH:TID_ROW_07": ("SYNTH:ORPHA_1001", "synthetic supplement S1", "2"),
    "SYNTH:TID_ROW_08": ("SYNTH:ORPHA_9001", "synthetic diet D1", "3"),
}
HELD_OUT_IDS = ("SYNTH:ORPHA_1001", "SYNTH:ORPHA_5555")
_CLASS_WORDS = {"pathogenic": "Pathogenic", "likely_pathogenic": "Likely pathogenic", "uncertain_significance": "Uncertain significance"}


def release_xml(entry: Mapping[str, Any], ids: Sequence[str]) -> bytes:
    """One release of the stand-in format, from a release entry of the R12 fixture and the identifiers that it lists."""
    lines = ["<OrphadataRelease>", f"  <Release version={quoteattr(entry['version'])} released={quoteattr(entry['released'])}/>", "  <DisorderList>"]
    for oid in ids:
        lines += ["    <Disorder>", f"      <OrphaId>{escape(oid)}</OrphaId>", f"      <Name>{escape(NAMES[oid])}</Name>"]
        if SYNONYMS.get(oid):
            lines += ["      <SynonymList>"] + [f"        <Synonym>{escape(s)}</Synonym>" for s in SYNONYMS[oid]] + ["      </SynonymList>"]
        if oid in entry["gene_association"]:
            lines.append(f"      <GeneAssociation>{'true' if entry['gene_association'][oid] else 'false'}</GeneAssociation>")
        rows = entry["epidemiology"].get(oid, [])
        if rows:
            lines.append("      <PrevalenceList>")
            for row in rows:
                lines += [
                    "        <Prevalence>",
                    f"          <PrevalenceType>{escape(row['type'])}</PrevalenceType>",
                    f"          <PrevalenceClass>{escape(row['class'])}</PrevalenceClass>",
                ]
                lines += [f"          <PrevalenceGeographic>{escape(row['geography'])}</PrevalenceGeographic>"]
                lines.append(f"          <ValidationStatus>{'Validated' if row['validated'] else 'Not validated'}</ValidationStatus>")
                if row["avg_per_100k"] is not None:
                    lines.append(f"          <AveragePer100k>{row['avg_per_100k']}</AveragePer100k>")
                lines.append("        </Prevalence>")
            lines.append("      </PrevalenceList>")
        lines.append("    </Disorder>")
    lines += ["  </DisorderList>", "</OrphadataRelease>"]
    return ("\n".join(lines) + "\n").encode("utf-8")


def oopd_export(fixture: Mapping[str, Any]) -> bytes:
    lines = ["row_id\tdesignation_text\tdesignated_on\tapproved_on"]
    lines += [f"{r['row_id']}\t{r['text']}\t{r['designated']}\t{r['approved'] or ''}" for r in fixture["oopd"]["rows"]]
    return ("\n".join(lines) + "\n").encode("utf-8")


def seed_table(fixture: Mapping[str, Any]) -> bytes:
    lines = ["row_id\torpha_id\tdisorder\ttherapy\tevidence_level\tsource_table"]
    for row in fixture["seed"]["rows"]:
        orpha, therapy, table = SEED_DETAILS[row["row_id"]]
        lines.append(f"{row['row_id']}\t{orpha}\t{NAMES[orpha]}\t{therapy}\t{row['source_level']}\t{table}")
    return ("\n".join(lines) + "\n").encode("utf-8")


def held_out_table() -> bytes:
    return ("orpha_id\n" + "\n".join(HELD_OUT_IDS) + "\n").encode("utf-8")


def landscape_ids(release_index: int, fixture: Mapping[str, Any]) -> list[str]:
    """Identifiers listed in one release: the first release lists only the diseases that have rows; the last lists every name."""
    entry = fixture["orphadata_releases"][release_index]
    return sorted(set(entry["epidemiology"]) | set(entry["gene_association"])) if release_index == 0 else sorted(NAMES)


def input_document(fixture: Mapping[str, Any]) -> dict[str, Any]:
    """The example input file: the raw file names, the snapshot dates and the two S21 input blocks of the R12 worked example."""
    return {
        "synthetic_notice": SYNTHETIC_HEADER,
        "retrieved_date": fixture["retrieved_date"],
        "retrieved_utc": "2026-12-23T10:00:00Z",
        "raw_files": {
            "orphadata_releases": [{"listed_release": "2026-07", "file": RELEASE_FILES[0]}, {"listed_release": "2026-12", "file": RELEASE_FILES[1]}],
            "oopd_export": {"file": OOPD_FILE, "exported_on": fixture["oopd"]["exported"]},
            "seed_first_keying": SEED_FILE,
            "seed_second_keying": SEED_SECOND_FILE,
            "held_out_ids": HELD_OUT_FILE,
        },
        "settings": {"stop_mode": "soft", "oopd_acquisition": "manual_export", "seed_policy": "static_dated_table", "individualized_max": 2, "cluster_max": 9},
        "landscape": base.landscape_input(),
        "population": base.population_input(),
    }


# ----- ClinVar exchanges for a replay transport -----------------------------------------------------------------------------------------------
def _response(body: Mapping[str, Any]) -> Response:
    return Response(200, (("content-type", "application/json; charset=UTF-8"),), json.dumps(body, sort_keys=True).encode("utf-8"), "replay:SYNTHETIC")


def _doc(uid: str, variant_id: str, records: Sequence[Mapping[str, str]], gene: str) -> dict[str, Any]:
    first = records[0]
    return {
        "uid": uid,
        "obj_type": "single nucleotide variant",
        "accession": f"VCV{uid.zfill(9)}",
        "accession_version": f"VCV{uid.zfill(9)}.1",
        "title": f"SYNTHETIC record {uid}",
        "variation_set": [
            {"measure_id": uid, "variation_loc": [], "cdna_change": "", "variant_type": "single nucleotide variant", "canonical_spdi": variant_id}
        ],
        "supporting_submissions": {"scv": [r["record_id"] for r in records], "rcv": []},
        "germline_classification": {
            "description": _CLASS_WORDS[first["classification"]],
            "last_evaluated": "2025/01/29 00:00",
            "review_status": "no assertion criteria provided",
            "trait_set": [],
        },
        "genes": [{"symbol": gene, "geneid": "0", "strand": "+", "source": "submitted"}],
        "molecular_consequence_list": [first["consequence"].replace("_", " ")],
        "protein_change": "",
    }


def clinvar_fixtures(symbol: str, rows: Sequence[Mapping[str, str]], first_uid: int, total_count: Optional[int] = None) -> list[Fixture]:
    """The esearch and esummary exchanges that give the rows of one gene: one variant record per variant id, one submission per row. `total_count` larger
    than the number of records makes the list truncated (a test uses it)."""
    grouped: dict[str, list[Mapping[str, str]]] = {}
    for row in rows:
        grouped.setdefault(row["variant_id"], []).append(row)
    uids = [str(first_uid + n) for n in range(len(grouped))]
    term = gene_term(symbol)
    search_request = NcbiESearch().build_request(db="clinvar", term=term, retmax=CLINVAR_PAGE)
    search_body = {
        "header": {"type": "esearch", "version": "0.3"},
        "esearchresult": {
            "count": str(len(uids) if total_count is None else total_count),
            "retmax": str(CLINVAR_PAGE),
            "retstart": "0",
            "idlist": uids,
            "translationset": [],
            "querytranslation": term,
        },
    }
    fixtures = [
        Fixture(
            kind=SYNTHETIC,
            fixture_id=f"s21_ext_esearch_{symbol}",
            adapter="ncbi.esearch",
            request=search_request,
            response=_response(search_body),
            header={"synthetic": True},
        )
    ]
    if uids:
        result: dict[str, Any] = {"uids": uids}
        for uid, (variant_id, records) in zip(uids, grouped.items()):
            result[uid] = _doc(uid, variant_id, records, symbol)
        summary_request = NcbiESummary().build_request(db="clinvar", ids=uids)
        body = {"header": {"type": "esummary", "version": "0.3"}, "result": result}
        fixtures.append(
            Fixture(
                kind=SYNTHETIC,
                fixture_id=f"s21_ext_esummary_{symbol}",
                adapter="ncbi.esummary",
                request=summary_request,
                response=_response(body),
                header={"synthetic": True},
            )
        )
    return fixtures


def clinvar_transport(clinvar_rows: Mapping[str, Mapping[str, Any]]) -> ReplayTransport:
    """A replay transport answering the ClinVar queries for every gene of the R12 fixture (uids are assigned in gene order, 1000 apart)."""
    fixtures: list[Fixture] = []
    for n, (symbol, entry) in enumerate(sorted(clinvar_rows.items())):
        fixtures += clinvar_fixtures(symbol, entry["rows"], 7_000_000 + 1000 * n)
    return ReplayTransport(fixtures)


# ----- files ----------------------------------------------------------------------------------------------------------------------------------
def dump(value: Any) -> str:
    return json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def example_files() -> dict[str, bytes]:
    """Relative path to bytes for every example file (deterministic)."""
    fixture = base.replay_fixture()
    files = {
        RELEASE_FILES[i]: with_synthetic_header(release_xml(fixture["orphadata_releases"][i], landscape_ids(i, fixture))) for i in range(len(RELEASE_FILES))
    }
    files[OOPD_FILE] = with_synthetic_header(oopd_export(fixture))
    files[SEED_FILE] = files[SEED_SECOND_FILE] = with_synthetic_header(seed_table(fixture))
    files[HELD_OUT_FILE] = with_synthetic_header(held_out_table())
    files[INPUT_FILE] = dump(input_document(fixture)).encode("utf-8")
    return files


def write_examples(directory: Path) -> list[Path]:
    """Write the example files under `directory` (created if needed); returns the paths in a stable order."""
    written = []
    for relative, data in sorted(example_files().items()):
        target = directory / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        written.append(target)
    return written


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="genoarch_landscape_ext.synthetic", description="Write the SYNTHETIC example files.")
    parser.add_argument("--out", required=True, type=Path)
    for path in write_examples(parser.parse_args(argv).out):
        print(path.name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
