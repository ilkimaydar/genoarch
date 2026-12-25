"""SYNTHETIC input and replay fixture for S21, generated from facts so they can be regenerated (`python -m genoarch_landscape.synthetic --out examples`).

Every disease, gene, identifier, count and date here is invented. Nothing is a real person, a real disease or a real source answer. The facts are chosen so that
the engine reproduces the three landscape outputs and the three population outputs of the spec's worked example
(`S21_examples/S21_worked_example.synthetic.json`):
a vitamin-responsive disorder with only a seed therapy (K4, off sequence), a channelopathy with trials and designations (K3), an ambiguous syndrome
group, and three
gene-disease targets for node 2. Research use only.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

LABEL = "SYNTHETIC, not a real person. Invented diseases, genes, counts and identifiers; no real patient data; not for any clinical use. Research use only."
FIXTURE_LABEL = "SYNTHETIC replay fixture. Invented answers of invented sources, not read from any service; not a real person; research use only."
RETRIEVED_UTC = "2026-12-23T10:00:00Z"


def _pin(version: str, licence: str, support: str, endpoint: str, released: str = "") -> dict[str, Any]:
    pin = {"version": version, "retrieved_utc": RETRIEVED_UTC, "licence_class": licence, "asof_support": support, "endpoint": endpoint}
    if released:
        pin["released"] = released
    return pin


def landscape_input() -> dict[str, Any]:
    """Node 1 input of the worked example (three candidates; no variants, phenotypes or age)."""
    return {
        "node": "indication_landscape",
        "case_id": "SYNTH-CASE-0001",
        "mode": "case",
        "as_of": "2026-12-23",
        "params": {"max_candidates": 3, "us_designations": True, "eu_designations": False, "treatable_seed": True, "drugcentral": False},
        "candidates": [
            {
                "rank": 1,
                "origin": "S05",
                "disease": {"id": "SYNTH:DIS_A", "label": "Synthetic vitamin-responsive disorder A"},
                "genes": [{"ensembl": "SYNTH:GENE_A", "symbol": "GENE_A"}],
                "moi": "AR",
            },
            {
                "rank": 2,
                "origin": "S05",
                "disease": {"id": "SYNTH:DIS_B", "label": "Synthetic channelopathy B"},
                "genes": [{"ensembl": "SYNTH:GENE_B", "symbol": "GENE_B"}],
                "moi": "AD",
            },
            {"rank": 3, "origin": "S08", "disease": {"id": "SYNTH:DIS_C_GROUP", "label": "Synthetic syndrome group C"}, "genes": [], "moi": "unknown"},
        ],
    }


def population_input() -> dict[str, Any]:
    """Node 2 input of the worked example. The variant ids are local and stay local."""

    def target(gene: str, disease: str, label: str, decision: str, mechanism: str, modality: str, variant: str, consequence: str) -> dict[str, Any]:
        return {
            "gene": {"ensembl": f"SYNTH:{gene}", "symbol": gene},
            "disease": {"id": f"SYNTH:{disease}", "label": label},
            "s09": {"decision": decision, "mechanism_set": [mechanism], "modalities_supported": [modality]},
            "variants": [{"id": variant, "consequence": consequence}],
        }

    return {
        "node": "addressable_population",
        "case_id": "SYNTH-CASE-0001",
        "as_of": "2026-12-23",
        "targets": [
            target(
                "GENE_B", "DIS_B", "Synthetic channelopathy B", "proceed_with_flags", "GoF", "allele_selective_reduction", "SYNTH-VAR-1", "missense_variant"
            ),
            target("GENE_D", "DIS_D", "Synthetic disorder D", "proceed", "LoF", "augment_or_replace", "SYNTH-VAR-2", "frameshift_variant"),
            target("GENE_E", "DIS_E", "Synthetic disorder E", "proceed_with_flags", "GoF", "allele_selective_reduction", "SYNTH-VAR-3", "missense_variant"),
        ],
    }


def example_input() -> dict[str, Any]:
    """The whole example input file: a label and both nodes."""
    return {"_label": LABEL, "landscape": landscape_input(), "population": population_input()}


def _trial(number: int, posted: str, interventional: bool, status: str, phase: str) -> dict[str, Any]:
    return {"nct_id": f"SYNTH:NCT_{number:04d}", "first_posted": posted, "interventional": interventional, "status": status, "phase": phase}


def _clinvar(gene: str, exact: tuple[str, str, int], group: int, consequence: str) -> dict[str, Any]:
    """A gene-level list: `exact` records of the case variant, `group` other distinct pathogenic variants, plus rows that must not be counted."""
    rows = [{"record_id": f"SYNTH:SCV_{gene}_{n}", "variant_id": exact[0], "consequence": exact[1], "classification": "pathogenic"} for n in range(exact[2])]
    rows += [
        {
            "record_id": f"SYNTH:SCV_{gene}_G{n:02d}",
            "variant_id": f"SYNTH-CV-{gene}-{n:02d}",
            "consequence": consequence,
            "classification": "pathogenic" if n % 2 else "likely_pathogenic",
        }
        for n in range(1, group + 1)
    ]
    rows += [
        {"record_id": f"SYNTH:SCV_{gene}_U1", "variant_id": f"SYNTH-CV-{gene}-U1", "consequence": consequence, "classification": "uncertain_significance"},
        {"record_id": f"SYNTH:SCV_{gene}_N1", "variant_id": f"SYNTH-CV-{gene}-N1", "consequence": "stop_gained", "classification": "pathogenic"},
    ]
    return {"truncated": False, "rows": rows}


def replay_fixture() -> dict[str, Any]:
    """The SYNTHETIC answers of every source for the example input. A query that is not here has no answer (the replay raises, as ReplayTransport does)."""
    group_g200, orpha_m201 = "SYNTH:ORPHA_G200", "SYNTH:ORPHA_M201"
    return {
        "_label": FIXTURE_LABEL,
        "fixture_id": "S21-REPLAY-SYNTH-0001",
        "retrieved_date": "2026-12-23",
        "resources": {
            "orphadata_science": _pin("SYNTHETIC-2026-12", "B", "exact", "local index built from the release files", "2026-12"),
            "clinicaltrials_gov_api_v2": _pin("live", "B", "approximate", "GET /api/v2/studies"),
            "fda_oopd_snapshot": _pin("SYNTHETIC-export-2026-12-20", "D", "approximate", "periodic export of the search results"),
            "pubmed_eutils": _pin("live", "B", "approximate", "esearch.fcgi db=pubmed"),
            "open_targets_platform": _pin("SYNTHETIC-26.09", "A", "exact", "POST /api/v4/graphql"),
            "treatable_seed": _pin("SYNTHETIC-seed-2021-01", "B", "exact", "versioned table in the repository", "2021-01"),
            "clinvar_eutils": _pin("live", "B", "approximate", "esearch and esummary, db=clinvar"),
        },
        "known_ids": ["SYNTH:DIS_A", "SYNTH:DIS_B", "SYNTH:DIS_C_GROUP"],
        "alignments": [
            {"from": "SYNTH:DIS_A", "to": "SYNTH:ORPHA_1001", "relation": "exact", "via": "orphadata_alignment"},
            {"from": "SYNTH:DIS_A", "to": "SYNTH:MONDO_A", "relation": "exact", "via": "orphadata_alignment"},
            {"from": "SYNTH:DIS_B", "to": "SYNTH:ORPHA_2001", "relation": "exact", "via": "orphadata_alignment"},
            {"from": "SYNTH:DIS_B", "to": "SYNTH:MONDO_B", "relation": "exact", "via": "open_targets_dbxref"},
            {"from": "SYNTH:DIS_C_GROUP", "to": "SYNTH:ORPHA_3001", "relation": "exact", "via": "orphadata_alignment"},
            {"from": "SYNTH:DIS_C_GROUP", "to": "SYNTH:ORPHA_3002", "relation": "exact", "via": "open_targets_dbxref"},
        ],
        "ontology": {"parents": {"SYNTH:ORPHA_2001": [group_g200]}, "manifestation_of": {orpha_m201: ["SYNTH:ORPHA_2001"]}},
        "orphadata_releases": [
            {
                "version": "SYNTHETIC-2026-07",
                "released": "2026-07",
                "epidemiology": {
                    "SYNTH:ORPHA_1001": [
                        {"type": "Point prevalence", "class": "1-9/100,000", "geography": "Worldwide", "avg_per_100k": None, "validated": True}
                    ],
                    "SYNTH:ORPHA_2001": [
                        {"type": "Prevalence at birth", "class": "Unknown", "geography": "Worldwide", "avg_per_100k": None, "validated": False}
                    ],
                },
                "gene_association": {"SYNTH:ORPHA_1001": True, "SYNTH:ORPHA_2001": True},
            },
            {
                "version": "SYNTHETIC-2026-12",
                "released": "2026-12",
                "epidemiology": {
                    "SYNTH:ORPHA_1001": [
                        {"type": "Point prevalence", "class": "1-9/100,000", "geography": "Worldwide", "avg_per_100k": None, "validated": True}
                    ],
                    "SYNTH:ORPHA_2001": [
                        {"type": "Prevalence at birth", "class": "1-9/1,000,000", "geography": "Worldwide", "avg_per_100k": None, "validated": False}
                    ],
                },
                "gene_association": {"SYNTH:ORPHA_1001": True, "SYNTH:ORPHA_2001": True},
            },
        ],
        "open_targets_xrefs": {"Synthetic syndrome group C": []},
        "pubmed": {
            '"synthetic vitamin-responsive disorder a"[tiab]': {"n": 640, "by_year": {"2018": 100, "2020": 120, "2022": 150, "2024": 160, "2026": 110}},
            '"synthetic channelopathy b"[tiab]': {"n": 310, "by_year": {"2019": 60, "2021": 80, "2023": 90, "2025": 60, "2026": 20}},
        },
        "open_targets_literature": {"SYNTH:MONDO_A": 700, "SYNTH:MONDO_B": 330},
        "open_targets_drugs": {
            "SYNTH:MONDO_A": [],
            "SYNTH:MONDO_B": [{"row_id": "SYNTH:OT_ROW_1", "disease_id": "SYNTH:MONDO_B", "stage": "PHASE_2"}],
        },
        "clinicaltrials": {
            "condition|Synthetic vitamin-responsive disorder A": [],
            "all_fields|GENE_A": [_trial(1, "2019-06-01", False, "COMPLETED", "NA")],
            "condition|Synthetic channelopathy B": [
                _trial(101, "2015-03-01", False, "COMPLETED", "NA"),
                _trial(102, "2021-09-10", True, "RECRUITING", "PHASE1"),
                _trial(103, "2022-05-20", True, "ACTIVE_NOT_RECRUITING", "PHASE2"),
            ],
            "all_fields|GENE_B": [
                _trial(102, "2021-09-10", True, "RECRUITING", "PHASE1"),
                _trial(103, "2022-05-20", True, "ACTIVE_NOT_RECRUITING", "PHASE2"),
                _trial(104, "2018-01-15", False, "COMPLETED", "NA"),
                _trial(105, "2023-08-01", False, "ACTIVE_NOT_RECRUITING", "NA"),
                _trial(106, "2024-11-30", False, "TERMINATED", "NA"),
            ],
        },
        "oopd": {
            "exported": "2026-12-20",
            "sha256": "0" * 64,
            "synonyms": {
                "synthetic channelopathy b": ["SYNTH:ORPHA_2001"],
                "synthetic channelopathy group": [group_g200],
                "cardiac complication of synthetic channelopathy b": [orpha_m201],
                "synthetic disorder z": ["SYNTH:ORPHA_9001"],
            },
            "rows": [
                {"row_id": "SYNTH:OOPD_1", "text": "Synthetic channelopathy B", "designated": "2019-03-01", "approved": None},
                {"row_id": "SYNTH:OOPD_2", "text": "Synthetic channelopathy group", "designated": "2021-07-15", "approved": None},
                {"row_id": "SYNTH:OOPD_3", "text": "Cardiac complication of synthetic channelopathy B", "designated": "2024-02-10", "approved": None},
                {"row_id": "SYNTH:OOPD_4", "text": "Synthetic disorder Z", "designated": "2020-01-05", "approved": "2023-04-01"},
            ],
        },
        "seed": {
            "literature_end": "2021-01",
            "rows": [
                {"row_id": "SYNTH:TID_ROW_07", "orpha_id": "SYNTH:ORPHA_1001", "source_level": "SYNTH-2"},
                {"row_id": "SYNTH:TID_ROW_08", "orpha_id": "SYNTH:ORPHA_9001", "source_level": "SYNTH-1"},
            ],
        },
        "snapshot_ids": {"SYNTH:DIS_A": "SYNTH-SNAP-0001", "SYNTH:DIS_B": "SYNTH-SNAP-0002"},
        "clinvar": {
            "GENE_B": _clinvar("B", ("SYNTH-VAR-1", "missense_variant", 4), 10, "missense_variant"),
            "GENE_D": _clinvar("D", ("SYNTH-VAR-2", "frameshift_variant", 0), 14, "frameshift_variant"),
            "GENE_E": _clinvar("E", ("SYNTH-VAR-3", "missense_variant", 0), 3, "missense_variant"),
        },
    }


def dump(value: Any) -> str:
    """The one serialisation of every example file: sorted keys, two-space indent, UTF-8 characters kept, LF, one final newline."""
    return json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def write_examples(directory: Path) -> list[Path]:
    """Write the two example files; rerunning changes nothing."""
    directory.mkdir(parents=True, exist_ok=True)
    written = []
    for name, value in (("s21_input.synthetic.json", example_input()), ("s21_replay_fixture.synthetic.json", replay_fixture())):
        path = directory / name
        path.write_text(dump(value), encoding="utf-8", newline="\n")
        written.append(path)
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write the SYNTHETIC S21 example input and replay fixture.")
    parser.add_argument("--out", required=True, help="directory to write into")
    args = parser.parse_args(argv)
    for path in write_examples(Path(args.out)):
        print("wrote", path.name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
