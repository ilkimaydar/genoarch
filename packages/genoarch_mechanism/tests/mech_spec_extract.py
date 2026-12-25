"""Values copied from `S06_examples/S06_worked_example.synthetic.json` (SYNTHETIC, not a real person), the specification's own worked example.

The file itself is not shipped here: two of its evidence lines (`"key": "<long name>"`) match the repository's secret-pattern scan, and the example file may
not be edited. The tests compare against this extract instead. Set `GENOARCH_S06_EXAMPLES_DIR` to the specification's `S06_examples` folder and
`test_mech_examples.py` checks that the extract still equals the file. `llr` values are the example's own (illustrative, not engine output).
"""

from __future__ import annotations

EXTRACT = {
    "label_prefix": "SYNTHETIC.",
    "scenario_1_input": {
        "case_id": "SYNTH-001",
        "as_of": "2026-12-23",
        "build": "GRCh38",
        "phenotype": {"present": ["HP:0001290", "HP:0001263", "HP:0001250", "HP:0000252"], "absent": ["HP:0000365"], "onset": ["HP:0003623"]},
        "operator_profile": "commercial",
        "candidates": [
            {
                "gene": {"symbol": "GENE_A", "hgnc": "SYNTH:A", "ensg": "ENSG_SYNTH_A"},
                "prior": 0.47,
                "variants": [{"id": "7-100000100-C-T", "consequence": "missense_variant"}],
            },
            {
                "gene": {"symbol": "GENE_B", "hgnc": "SYNTH:B", "ensg": "ENSG_SYNTH_B"},
                "prior": 0.12,
                "variants": [{"id": "5-500000500-A-G", "consequence": "intron_variant", "splice_dist": 8}],
            },
            {
                "gene": {"symbol": "GENE_C", "hgnc": "SYNTH:C", "ensg": "ENSG_SYNTH_C"},
                "prior": 0.05,
                "variants": [{"id": "3-300000300-T-C", "consequence": "missense_variant"}, {"id": "3-300000900-G-A", "consequence": "missense_variant"}],
            },
        ],
        "params": {"alpha6": 0.05, "min_families": 2, "lr_plausible": 4},
    },
    "scenario_1_verdicts": [
        {
            "gene": "GENE_A",
            "verdict": "plausible",
            "llr": 3.1,
            "abstention_codes": [],
            "families": {"expression": 1.1, "network": 0.7, "organism": 1.3, "variant_effect": None},
        },
        {
            "gene": "GENE_B",
            "verdict": "unassessable",
            "llr": None,
            "abstention_codes": ["FAMILY_COVERAGE_LOW"],
            "families": {"expression": 0.3, "variant_effect": None},
        },
        {
            "gene": "GENE_C",
            "verdict": "unassessable",
            "llr": -1.8,
            "abstention_codes": ["IMPLAUSIBLE_WITHHELD"],
            "families": {"expression": -0.9, "network": -0.4, "organism": -0.5},
        },
    ],
    "scenario_1_risk_ledger": {"stage": "S06", "alpha_spent": None, "guarantee": "none", "stratum": "nervous_system", "n_cal": 62},
    "scenario_1_run_flags": {
        "licence_taint": "CC-BY-SA-3.0",
        "modules_blocked": [
            {"module": "spliceai", "reason": "weights CC BY-NC 4.0; operator_profile=commercial"},
            {"module": "alphagenome", "reason": "non-commercial organisations only; operator_profile=commercial"},
        ],
        "stale_evidence": False,
    },
    "scenario_1_graph_edges": [
        {"from": "GENE_A", "to": "HP:0001250", "type": "ortholog_model_phenotype_concordant", "source": "Alliance", "date": "2026-12-23", "stage": "S06"}
    ],
    "scenario_2_gene_a": {
        "verdict": "unassessable",
        "abstention": {
            "code": "TISSUE_NOT_COVERED",
            "message": "Mechanism could not be assessed for GENE_A: the tissues and cell types implied by this phenotype "
            "(SYNTH:TISSUE_X) are not measured in any expression resource consulted at the neonatal stage. "
            "Missing expression data is not evidence against a mechanism, so no expression-based support or "
            "contradiction was counted.",
            "resolves_with": [
                {"action": "name the affected tissue or cell type yourself (tissue_override)"},
                {"action": "add a single-cell or fetal dataset of the affected tissue"},
                {"action": "RNA-seq from a clinically accessible tissue of the patient"},
            ],
        },
    },
}
