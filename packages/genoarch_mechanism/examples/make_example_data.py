"""Generator of the SYNTHETIC example data of genoarch_mechanism: the reference bundle, the calibration tables and the replay fixtures.

SYNTHETIC, not a real person. Every identifier, number, score and response below is invented for the tests and the README example; the response shapes
are written for this package's parsers and were not read from any service. Rerunning this script changes nothing (it has no clock and no random source
beyond a seeded generator). Run from the repository root:

    P=packages; PYTHONPATH=$P/genoarch_mechanism:$P/genoarch_schema:$P/genoarch_prov:$P/genoarch_resources:$P/genoarch_connectors:$P/genoarch_interop \
        python3 packages/genoarch_mechanism/examples/make_example_data.py
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

from genoarch_connectors.fixtures_io import SYNTHETIC, Fixture, dumps_fixture
from genoarch_connectors.wire import Response, compact_json_bytes
from genoarch_mechanism.sources import AlliancePhenotypes, GtexMedianExpression, HpaGene, StringGetIds, StringNetwork, StringVersion, UcscTrackData

HERE = Path(__file__).resolve().parent
LABEL = "SYNTHETIC, not a real person. Invented identifiers, numbers and response shapes for tests and the README example; not engine output on real data."
SEEDS = {"HP:0001250": ["SYNSEED1", "SYNSEED2", "SYNSEED3", "SYNSEED4"], "HP:0001263": ["SYNSEED2", "SYNSEED5"]}
NULL = [f"SYNNULL{i:02d}" for i in range(20)]
BACKGROUND = [0.1, 0.4, 0.8, 1.2, 2.0, 3.0, 4.5, 6.0, 8.0, 10.0, 13.0, 17.0, 22.0, 30.0, 40.0, 55.0, 75.0, 100.0, 150.0, 250.0]
TISSUES = {"UBERON:0000955": "brain", "UBERON:0000956": "cerebral cortex", "UBERON:0002037": "cerebellum", "UBERON:0001134": "skeletal muscle tissue"}
GENES = {
    # symbol: (ensg, tissue value for every tissue, linked seeds, orthologs {id: (species, rank, annotations)})
    "GENE_A": ("ENSG_SYNTH_A", 120.0, ["SYNSEED1", "SYNSEED2", "SYNSEED3", "SYNSEED4"], "A"),
    "GENE_B": ("ENSG_SYNTH_B", 9.0, None, None),
    "GENE_C": ("ENSG_SYNTH_C", 1.0, [], "C"),
    "GENE_D": ("ENSG_SYNTH_D", 1.0, [], "D"),
}
ANN_EXPERIMENTAL = {"negated": False, "evidenceType": "experimental", "genotypeGeneCount": 1}
ORTHOLOG_ANNOTATIONS = {
    "MGI:SYNTH_A1": [
        {"termIds": ["HP:0001250", "HP:0001263", "HP:0001290"], **ANN_EXPERIMENTAL},
        {"termIds": ["HP:0000365"], **{**ANN_EXPERIMENTAL, "negated": True}},
        {"termIds": ["HP:0000252"], **{**ANN_EXPERIMENTAL, "evidenceType": "inferred_from_orthology"}},
        {"termIds": ["HP:0001252"], **{**ANN_EXPERIMENTAL, "genotypeGeneCount": 2}},
    ],
    "MGI:SYNTH_A2": [{"termIds": ["HP:0000252"], **ANN_EXPERIMENTAL}],
    "ZFIN:SYNTH_A1": [{"termIds": ["HP:0001250"], **ANN_EXPERIMENTAL}],
    "MGI:SYNTH_C1": [{"termIds": ["HP:0000365"], **ANN_EXPERIMENTAL}],
    "MGI:SYNTH_D1": [{"termIds": ["HP:0000365"], **ANN_EXPERIMENTAL}],
}
ORTHOLOGS = {
    "GENE_A": [
        {"id": "MGI:SYNTH_A1", "species": "mouse", "rank": 1},
        {"id": "MGI:SYNTH_A2", "species": "mouse", "rank": 2},
        {"id": "ZFIN:SYNTH_A1", "species": "zebrafish", "rank": 1},
    ],
    "GENE_C": [{"id": "MGI:SYNTH_C1", "species": "mouse", "rank": 1}],
    "GENE_D": [{"id": "MGI:SYNTH_D1", "species": "mouse", "rank": 1}],
}


def llr_bins(prefix: str, cuts: list[float], llrs: list[float], widths: list[float]) -> list[dict]:
    """Hand-set bins: contiguous from minus to plus infinity, interval = llr plus or minus a half width."""
    out = []
    for i, (llr, half) in enumerate(zip(llrs, widths)):
        out.append(
            {
                "id": f"{prefix}{i + 1}",
                "lo": None if i == 0 else cuts[i - 1],
                "hi": None if i == len(llrs) - 1 else cuts[i],
                "llr": llr,
                "ci80": [round(llr - half, 2), round(llr + half, 2)],
            }
        )
    return out


def calibration() -> dict:
    expr = llr_bins("E", [20, 40, 60, 80], [-0.9, -0.4, 0.3, 0.7, 1.1], [0.7, 0.6, 0.7, 0.6, 0.6])
    rng = random.Random("synthetic-strata")
    nervous = sorted(round(rng.gauss(1.8, 1.1), 2) for _ in range(62))
    muscle = sorted(round(rng.gauss(1.8, 1.0), 2) for _ in range(140))
    label = "SYNTHETIC hand-set table: not calibrated on any real data"

    def table(module: str, family: str, unit: str, n: int, bins: list[dict]) -> dict:
        return {"module": module, "family": family, "unit": unit, "n_cal": n, "label": label, "bins": bins}

    return {
        "_label": LABEL,
        "label": "SYNTHETIC calibration tables and strata for the genoarch_mechanism examples",
        "modules": {
            "gtex": table("gtex", "expression", "weighted percentile of median TPM, 0 to 100", 410, expr),
            "hpa": table("hpa", "expression", "weighted percentile of nTPM, 0 to 100", 410, expr),
            "string": table("string", "network", "z of seed proximity against the matched null", 388, llr_bins("N", [0, 1], [-0.4, 0.1, 0.7], [0.6, 0.6, 0.6])),
            "alliance": table(
                "alliance", "organism", "best ortholog model Jaccard, 0 to 1", 297, llr_bins("O", [0.05, 0.2, 0.5], [-0.5, 0.2, 0.8, 1.3], [0.6, 0.6, 0.6, 0.7])
            ),
            "spliceai": table(
                "spliceai",
                "variant_effect",
                "largest of the four delta scores, 0 to 1",
                150,
                llr_bins("V", [0.2, 0.5, 0.8], [-0.3, 0.4, 1.5, 2.6], [0.6, 0.6, 0.7, 0.8]),
            ),
        },
        "strata": {
            "nervous_system": {"name": "nervous_system", "n_cal": 62, "causal_llrs": nervous},
            "musculoskeletal": {"name": "musculoskeletal", "n_cal": 140, "causal_llrs": muscle},
        },
        "family_residual_correlation": 0.12,
    }


def reference() -> dict:
    background = {m: {t: sorted(BACKGROUND) for t in TISSUES} for m in ("gtex", "hpa")}
    return {
        "_label": LABEL,
        "label": "SYNTHETIC reference bundle for the genoarch_mechanism examples: the organ-system table is invented and has had no clinician review",
        "organ_table": {
            "HP:0001290": {"uberon": ["UBERON:0002037"], "cell_types": ["CL:0000540"], "organ_system": "nervous_system"},
            "HP:0001263": {"uberon": ["UBERON:0000955", "UBERON:0000956"], "cell_types": ["CL:0000540"], "organ_system": "nervous_system"},
            "HP:0001250": {"uberon": ["UBERON:0000956"], "cell_types": ["CL:0000540", "CL:0000127"], "organ_system": "nervous_system"},
            "HP:0000252": {"uberon": ["UBERON:0000955"], "cell_types": ["CL:0000127"], "organ_system": "nervous_system"},
            "HP:0001252": {"uberon": ["UBERON:0001134"], "organ_system": "musculoskeletal"},
        },
        "stage_table": {"HP:0003623": "neonatal_onset", "HP:0011463": "childhood_onset"},
        "stage_order": ["prenatal_onset", "neonatal_onset", "infantile_onset", "childhood_onset", "adult_onset"],
        "information_content": {},
        "tissue_coverage": {"GTEx": sorted(TISSUES), "HPA": sorted(TISSUES)},
        "gencode_ids": {"gtex_v8": {ensg: f"{ensg}.1" for symbol, (ensg, *_rest) in GENES.items() if symbol != "GENE_C"}},
        "hpa_tissue_names": {name: uberon for uberon, name in TISSUES.items()},
        "expression_background": background,
        "network_seeds": SEEDS,
        "network_null": {symbol: NULL for symbol in GENES},
        "orthologs": ORTHOLOGS,
        "pins": {
            "string": [{"version": "12.0", "published_at": "2024-01-01"}],
            "alliance": [{"version": "SYNTH-RELEASE-1", "published_at": "2026-12-01"}],
            "ucsc": [{"version": "hg38", "published_at": "2020-01-01", "pin_kind": "assembly"}],
            "spliceai": [{"version": "SYNTH-1", "published_at": "2026-01-01"}],
            "pangolin": [{"version": "SYNTH-1", "published_at": "2026-01-01"}],
            "splicevault": [{"version": "SYNTH-1", "published_at": "2026-01-01"}],
            "alphagenome": [{"version": "SYNTH-1", "published_at": "2026-01-01"}],
        },
        "attribution": {name: f"SYNTHETIC placeholder attribution text for {name}" for name in ("HPA", "STRING", "Alliance", "UCSC", "SpliceAI")},
        "splice": {"spliceai": {"5-500000500-A-G": {"ds_ag": 0.02, "ds_al": 0.05, "ds_dg": 0.01, "ds_dl": 0.71, "mane_select_recomputed": True}}},
    }


def _fixture(adapter, params: dict, body, name: str, status: int = 200) -> Fixture:
    request = adapter.build_request(**params)
    response = Response(status, (("content-type", "application/json"),), compact_json_bytes(body))
    header = {
        "plan_sections": ["S06 3"],
        "unverified_fields": ["the whole response shape: written for this package's parser, not read from the service"],
        "title": name,
        "label": LABEL,
    }
    return Fixture(SYNTHETIC, f"synthetic-{name}", adapter.name, request, response, header)


def fixtures() -> list[tuple[str, Fixture]]:
    out: list[tuple[str, Fixture]] = []
    for symbol, (ensg, value, linked, orth) in GENES.items():
        if symbol != "GENE_C":
            rows = [
                {"tissueSiteDetailId": f"SYNTH_{name.replace(' ', '_')}", "ontologyId": uberon, "median": value, "unit": "TPM", "datasetId": "gtex_v8"}
                for uberon, name in TISSUES.items()
            ]
            out.append(
                (f"gtex_{symbol}", _fixture(GtexMedianExpression(), {"gencode_id": f"{ensg}.1", "dataset_id": "gtex_v8"}, {"data": rows}, f"gtex-{symbol}"))
            )
        ntpm = {name: value for name in TISSUES.values()}
        for host in ("www.proteinatlas.org", "v25.proteinatlas.org"):
            tag = host.split(".")[0]
            out.append(
                (
                    f"hpa_{symbol}_{tag}",
                    _fixture(
                        HpaGene(), {"ensg": ensg, "host": host}, {"Ensembl": ensg, "RNA tissue specific nTPM": ntpm, "release": "SYNTH"}, f"hpa-{symbol}-{tag}"
                    ),
                )
            )
        match = [] if linked is None else [{"queryItem": symbol, "stringId": f"9606.SYN{symbol}", "preferredName": symbol, "ncbiTaxonId": 9606}]
        out.append((f"string_ids_{symbol}", _fixture(StringGetIds(), {"identifiers": [symbol]}, match, f"string-ids-{symbol}")))
        if linked is not None:
            seeds = sorted({s for seed_list in SEEDS.values() for s in seed_list})
            edges = [{"preferredName_A": symbol, "preferredName_B": s, "escore": 0.8, "dscore": 0.0, "tscore": 0.9} for s in linked]
            edges += [{"preferredName_A": NULL[i], "preferredName_B": "SYNSEED1", "escore": 0.0, "dscore": 0.75, "tscore": 0.0} for i in range(0, 20, 5)]
            edges.append(
                {"preferredName_A": symbol, "preferredName_B": "SYNSEED5", "escore": 0.2, "dscore": 0.1, "tscore": 0.99}
            )  # text mining only: must not count
            out.append(
                (
                    f"string_network_{symbol}",
                    _fixture(StringNetwork(), {"identifiers": [symbol, *seeds, *NULL], "required_score": 700}, edges, f"string-network-{symbol}"),
                )
            )
        for ortholog in ORTHOLOGS.get(symbol, []):
            results = ORTHOLOG_ANNOTATIONS[ortholog["id"]]
            out.append(
                (
                    f"alliance_{ortholog['id']}",
                    _fixture(
                        AlliancePhenotypes(),
                        {"gene_id": ortholog["id"]},
                        {"total": len(results), "results": results, "release": "SYNTH-RELEASE-1"},
                        f"alliance-{ortholog['id']}",
                    ),
                )
            )
    out.append(("string_version", _fixture(StringVersion(), {}, [{"string_version": "12.0"}], "string-version")))
    for track, value in (("phyloP100way", 4.2), ("phastCons100way", 0.98)):
        params = {"genome": "hg38", "track": track, "chrom": "chr5", "start": 500000499, "end": 500000500}
        out.append(
            (
                f"ucsc_{track}",
                _fixture(
                    UcscTrackData(),
                    params,
                    {"genome": "hg38", "track": track, "chrom": "chr5", track: [{"start": 500000499, "end": 500000500, "value": value}]},
                    f"ucsc-{track}",
                ),
            )
        )
    return out


def main() -> int:
    (HERE / "reference").mkdir(exist_ok=True)
    (HERE / "reference" / "calibration.synthetic.json").write_text(json.dumps(calibration(), indent=1, sort_keys=False) + "\n", encoding="utf-8")
    (HERE / "reference" / "reference.synthetic.json").write_text(json.dumps(reference(), indent=1) + "\n", encoding="utf-8")
    folder = HERE / "fixtures" / "synthetic"
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("SYNTHETIC_*.json"):
        old.unlink()
    items = fixtures()
    for name, fixture in items:
        (folder / f"SYNTHETIC_{name.replace(chr(58), chr(45))}.json").write_text(dumps_fixture(fixture), encoding="utf-8")
    print(f"wrote {len(items)} fixtures, the reference bundle and the calibration tables under {HERE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
