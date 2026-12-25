"""Generator of the SYNTHETIC example data of genoarch_mechanism_ext: the case file, the reference bundle, the score-to-LLR tables and the replay fixtures.

SYNTHETIC, not a real person. Every identifier, number, score and response below is invented for the tests and the README example; the response shapes
are written for this package's parsers and were not read from any service. Rerunning this script changes nothing (it has no clock and no random source).
Run from the repository root:

    P=packages
    export PYTHONPATH=$P/genoarch_mechanism_ext:$P/genoarch_mechanism:$P/genoarch_omics:$P/genoarch_schema:$P/genoarch_prov
    export PYTHONPATH=$PYTHONPATH:$P/genoarch_resources:$P/genoarch_connectors:$P/genoarch_interop
    python3 $P/genoarch_mechanism_ext/examples/make_example_data.py [--golden]

`--golden` also rewrites the golden output from the current code.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from genoarch_connectors.fixtures_io import SYNTHETIC, Fixture, dumps_fixture
from genoarch_connectors.wire import Response, compact_json_bytes
from genoarch_mechanism.sources import GtexMedianExpression
from genoarch_mechanism_ext.s06_expression import CellGuideMarkers

HERE = Path(__file__).resolve().parent
NOTICE = "SYNTHETIC, not a real person"
LABEL = NOTICE + ". Invented identifiers, numbers and response shapes for tests and the README example; not output on real data."
SNAPSHOT = "SYNTH-SNAP-1"
CELL_MARKERS = {
    "SYNTH:CELL_A": [{"symbol": "GENE_A", "marker_score": 0.91}, {"symbol": "GENE_X", "marker_score": 0.55}],
    "SYNTH:CELL_B": [{"symbol": "GENE_B", "marker_score": 0.72}],
}
GTEX_ROWS = {"SYNTH:ORGAN_A": 90.0, "SYNTH:ORGAN_B": 6.0, "SYNTH:ORGAN_C": 0.5}


def llr_bins(prefix: str, cuts: list[float], llrs: list[float], widths: list[float]) -> list[dict]:
    """Hand-set bins, contiguous from minus to plus infinity; interval = llr plus or minus a half width."""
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
    label = "SYNTHETIC hand-set table: not calibrated on any real data"
    bins = llr_bins("V", [0.2, 0.5, 0.8], [-0.3, 0.4, 1.5, 2.6], [0.6, 0.6, 0.7, 0.8])
    table = {"family": "variant_effect", "unit": "largest of the four delta scores, 0 to 1", "n_cal": 150, "label": label, "bins": bins}
    return {
        "synthetic_notice": NOTICE,
        "_label": LABEL,
        "label": "SYNTHETIC score-to-LLR tables for the genoarch_mechanism_ext examples",
        "modules": {"spliceai": {"module": "spliceai", **table}, "pangolin": {"module": "pangolin", **table}},
        "strata": {},
        "family_residual_correlation": 0.12,
    }


def reference() -> dict:
    return {
        "synthetic_notice": NOTICE,
        "_label": LABEL,
        "label": "SYNTHETIC reference bundle for the genoarch_mechanism_ext examples: the organ rows are invented and have had no clinician review",
        "organ_table": {},
        "stage_table": {"HP:9990010": "neonatal_onset"},
        "stage_order": ["prenatal_onset", "neonatal_onset", "infantile_onset", "childhood_onset", "adult_onset"],
        "tissue_coverage": {"GTEx": ["SYNTH:ORGAN_A", "SYNTH:ORGAN_B", "SYNTH:ORGAN_C"], "HPA": ["SYNTH:ORGAN_A"]},
        "gencode_ids": {"gtex_v8": {"ENSG_SYNTH_A": "ENSG_SYNTH_A.1"}},
        "pins": {
            "gtex": [],
            "pangolin": [{"version": "SYNTH-1", "published_at": "2026-01-01"}],
            "spliceai": [{"version": "SYNTH-1", "published_at": "2026-01-01"}],
        },
        "attribution": {"STRING": "SYNTHETIC placeholder attribution text for STRING"},
    }


def case() -> dict:
    """The one input file of the worked example: an S06 part and an S07 part. Ids are made up and well formed; none belongs to a real person."""
    qc = {"dna_rna_concordance": 0.97, "outlier_sample": False}
    ref_rna = {
        "kind": "byo",
        "n_ref": 96,
        "sha256": "SYNTHETIC",
        "licence_class": "D",
        "build": "GRCh38",
        "annotation": "placeholder",
        "strand": "no",
        "paired": True,
        "library": "polyA",
        "tissue": "cultured_fibroblast",
    }
    ref_protein = {**ref_rna, "sha256": "SYNTHETIC", "build": "not_applicable", "annotation": "not_applicable", "strand": "not_applicable", "paired": False}
    return {
        "synthetic_notice": NOTICE,
        "case_id": "SYN-EXT-01",
        "knowledge_asof": "2026-12-23",
        "s06": {
            "operator_profile": "non_commercial_org",
            "gene": {"symbol": "GENE_A", "ensg": "ENSG_SYNTH_A"},
            "phenotype": {"present": ["HP:9990001", "HP:9990002", "HP:9990003"], "onset": ["HP:9990010"]},
            "mapping": {
                "organ_rows": {
                    "HP:9990001": {
                        "term": {"uberon": ["SYNTH:ORGAN_A"], "cell_types": ["SYNTH:CELL_A"], "organ_system": "nervous_system"},
                        "row_review": "UNREVIEWED_DRAFT",
                    },
                    "HP:9990002": {
                        "term": {"uberon": ["SYNTH:ORGAN_A", "SYNTH:ORGAN_B"], "cell_types": ["SYNTH:CELL_B"], "organ_system": "nervous_system"},
                        "row_review": "UNREVIEWED_DRAFT",
                    },
                },
                "parents": {"HP:9990003": ["HP:9990002"]},
            },
            "cellguide": {"snapshot": SNAPSHOT, "pins": [{"snapshot": SNAPSHOT, "published_at": "2026-06-01"}]},
            "gtex_dataset": "gtex_v8",
            "gtex_date_record": {
                "dataset_id": "gtex_v8",
                "published_at": "2020-01-01",
                "recorded_by_role": "reviewer",
                "recorded_on": "2026-12-24",
                "evidence_ref": "SYNTH-GTEX-DATE-NOTE",
            },
            "splicing": {
                "mane": {
                    "GENE_A": {
                        "gene": "GENE_A",
                        "transcript": "SYNTH_TX_A1",
                        "chrom": "5",
                        "exons": [[500000001, 500000500], [500001001, 500001500], [500002001, 500002500]],
                    }
                },
                "variants": [
                    {
                        "key": "5-500000501-A-G",
                        "consequence": "intron_variant",
                        "precomputed": {
                            "spliceai": {
                                "module": "spliceai",
                                "ds_ag": 0.02,
                                "ds_al": 0.05,
                                "ds_dg": 0.01,
                                "ds_dl": 0.71,
                                "annotation_transcript": "SYNTH_TX_A1",
                                "annotation_distance": 1,
                            },
                            "pangolin": {
                                "module": "pangolin",
                                "ds_ag": 0.01,
                                "ds_al": 0.04,
                                "ds_dg": 0.02,
                                "ds_dl": 0.66,
                                "annotation_transcript": "SYNTH_TX_OTHER",
                                "annotation_distance": 1,
                            },
                        },
                    },
                    {"key": "5-500001250-C-T", "consequence": "missense_variant", "precomputed": {}},
                ],
                "vault": {
                    "label": "SYNTHETIC lookup table, invented events",
                    "sites": {
                        "5-500000501-A-G": [
                            {"kind": "exon_skipping", "offset_bp": None, "fraction": 0.6},
                            {"kind": "cryptic_donor", "offset_bp": -12, "fraction": 0.2},
                        ]
                    },
                },
            },
            "abstentions": [
                {
                    "code": "TISSUE_NOT_COVERED",
                    "message": (
                        "No tissue of the affected set is measured by a resource that counts absence for this stage, so no expression evidence can be given."
                    ),
                    "resolves_with": [{"action": "name the affected tissue so that a covered resource can be read", "quantity": None}],
                },
                {
                    "code": "LICENCE_GATE",
                    "message": "A module was withheld by the licence gate for this operator profile. Its row says which module and which licence rule applied.",
                    "resolves_with": [{"action": "use a permitted alternative module for this family", "quantity": None}],
                },
            ],
        },
        "s07": {
            "local": {
                "synthetic_notice": NOTICE,
                "case_id": "SYN-EXT-01",
                "knowledge_asof": "2026-12-23",
                "assay_date": "2026-10-01",
                "tissue": "cultured_fibroblast",
                "nota_prior": 0.1,
                "lab_note": "free text that is not part of the S07 schema and is dropped",
                "candidates": [
                    {
                        "id": "c1",
                        "gene_symbol": "GENE_A",
                        "variant": "5-500000501-A-G",
                        "prior": 0.5,
                        "mechanism": "splice",
                        "s04_bin": "high",
                        "expected_fc": None,
                    },
                    {
                        "id": "c2",
                        "gene_symbol": "GENE_B",
                        "variant": "7-100000100-C-T",
                        "prior": 0.3,
                        "mechanism": "LoF_other",
                        "s04_bin": None,
                        "expected_fc": None,
                    },
                    {
                        "id": "c3",
                        "gene_symbol": "GENE_C",
                        "variant": "9-30000400-A-G",
                        "prior": 0.1,
                        "mechanism": "GoF_DN",
                        "s04_bin": None,
                        "expected_fc": None,
                    },
                ],
                "lanes": [
                    {
                        "lane": "expression",
                        "pipeline": {"tool": "outrider-class (synthetic)", "version": "SYNTHETIC", "params": {"max_iter": 20, "seed": 1}},
                        "reference": ref_rna,
                        "qc": qc,
                        "rows": [{"candidate_id": "c1", "p": 0.0031, "effect": -0.42, "mu": 380.0, "phi": 0.02, "sample_label": "dropped"}],
                    }
                ],
            },
            "protein": {
                "mode": "results",
                "pipeline": {"tool": "protein-outlier-class (synthetic)", "version": "SYNTHETIC", "params_sha256": "SYNTHETIC"},
                "reference": ref_protein,
                "qc": {"normalised": True},
                "calls": [
                    {"candidate_id": "c1", "p": 0.0006, "log2_ratio": -1.4, "n_observed": 38, "n_samples": 40},
                    {"candidate_id": "c2", "p": 0.42, "log2_ratio": -0.1, "n_observed": 40, "n_samples": 40},
                    {"candidate_id": "c3", "p": 0.9, "log2_ratio": 0.0, "n_observed": 8, "n_samples": 40},
                ],
            },
            "metabolite": {
                "pipeline": {"tool": "metabolite-z-class (synthetic)", "version": "SYNTHETIC", "params_sha256": "SYNTHETIC"},
                "reference": {**ref_protein, "sha256": "SYNTHETIC"},
                "qc": {"normalised": True},
                "features": [
                    {"feature_id": "FEAT_1", "value": 9.2, "ref_mean": 5.0, "ref_sd": 1.2, "n_ref": 60},
                    {"feature_id": "FEAT_2", "value": 1.1, "ref_mean": 3.0, "ref_sd": 0.9, "n_ref": 60},
                    {"feature_id": "FEAT_3", "value": 4.0, "ref_mean": 4.1, "ref_sd": 1.0, "n_ref": 12},
                ],
                "expectations": {
                    "label": "SYNTHETIC expectation table, invented",
                    "genes": {
                        "GENE_A": [
                            {"feature_id": "FEAT_1", "direction": "up", "pathway": "PATHWAY_1", "source": "Reactome"},
                            {"feature_id": "FEAT_2", "direction": "down", "pathway": "PATHWAY_1", "source": "Reactome"},
                            {"feature_id": "FEAT_3", "direction": "up", "pathway": "PATHWAY_2", "source": "Rhea"},
                        ]
                    },
                },
            },
            "reference_checks": [
                {"resource": "zenodo_4646823", "claimed_class": "B", "kind": "public"},
                {"resource": "gtex_summaries", "claimed_class": "A", "kind": "public"},
                {"resource": "hmdb", "claimed_class": "D", "kind": "public"},
                {"resource": "pride", "claimed_class": "D", "kind": "public"},
            ],
        },
    }


def _fixture(adapter, params: dict, body, name: str) -> Fixture:
    request = adapter.build_request(**params)
    response = Response(200, (("content-type", "application/json"),), compact_json_bytes(body))
    header = {
        "plan_sections": ["S06 3"],
        "unverified_fields": ["the whole response shape: written for this package's parser, not read from the service"],
        "title": name,
        "label": LABEL,
    }
    return Fixture(SYNTHETIC, f"synthetic-{name}", adapter.name, request, response, header)


def fixtures() -> list[tuple[str, Fixture]]:
    out = []
    for cl_id, markers in CELL_MARKERS.items():
        out.append(
            (
                f"cellguide_{cl_id.replace(':', '-')}",
                _fixture(CellGuideMarkers(), {"snapshot": SNAPSHOT, "cl_id": cl_id}, {"marker_genes": markers}, f"cellguide-{cl_id.replace(':', '-')}"),
            )
        )
    rows = [
        {"tissueSiteDetailId": f"SYNTH_{u.split(':')[1]}", "ontologyId": u, "median": v, "unit": "TPM", "datasetId": "gtex_v8"} for u, v in GTEX_ROWS.items()
    ]
    out.append(("gtex_GENE_A", _fixture(GtexMedianExpression(), {"gencode_id": "ENSG_SYNTH_A.1", "dataset_id": "gtex_v8"}, {"data": rows}, "gtex-GENE_A")))
    return out


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main(argv: list[str]) -> int:
    write_json(HERE / "case_ext.synthetic.json", case())
    write_json(HERE / "reference" / "ext_reference.synthetic.json", reference())
    write_json(HERE / "reference" / "ext_calibration.synthetic.json", calibration())
    folder = HERE / "fixtures" / "synthetic"
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("SYNTHETIC_*.json"):
        old.unlink()
    items = fixtures()
    for name, fixture in items:
        body = {"synthetic_notice": NOTICE, **json.loads(dumps_fixture(fixture))}  # the loader of genoarch_connectors accepts the extra top-level field
        (folder / f"SYNTHETIC_{name}.json").write_text(json.dumps(body, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote the case, the reference bundle, the score tables and {len(items)} fixtures under {HERE}")
    if "--golden" in argv:
        from genoarch_mechanism_ext.example import render, run_example

        (HERE / "golden_ext.synthetic.json").write_text(render(run_example(HERE / "case_ext.synthetic.json", HERE)), encoding="utf-8")
        print("wrote the golden output")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
