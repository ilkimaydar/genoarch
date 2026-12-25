"""Synthetic builders for the tests and the worked example. SYNTHETIC, not a real person: invented genes, diseases, records and pins; research use only.

The S09 objects are made by S09's own reference table (`tests/fixtures/modality_fit_s09_reference.synthetic.py`, a byte copy of
`S09_examples/modality_fit.py`), so the states S18 copies come from S09's rule table and not from this package. Every function here is deterministic.
Pin ids (101, 102, 103) are synthetic labels, not real pins.
"""

from __future__ import annotations

import copy
import importlib.util
import sys
from pathlib import Path
from typing import Any, Optional

from genoarch_feasibility import digest_of_raw

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True  # loading the S09 copy by path must not leave a cache folder in tests/fixtures


def _load_s09_reference() -> Any:
    spec = importlib.util.spec_from_file_location("s09_modality_fit_reference", str(HERE / "fixtures" / "modality_fit_s09_reference.synthetic.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


S09 = _load_s09_reference()
RUN_ID = "RUN-SYNTH-001"
ASOF = "2026-12-23"
TISSUE = "UBERON:9999991"  # a synthetic tissue id
LABEL = "SYNTHETIC, not a real person. Invented genes, diseases and records; no real patient data; research use only."
MODALITIES = tuple(S09.TABLE)
FAMILY = {
    "augment_or_replace": "replacement",
    "potentiate_correct_readthrough": "small_molecule",
    "redirect_splicing": "oligonucleotide",
    "allele_selective_reduction": "oligonucleotide",
    "total_reduction": "oligonucleotide",
    "substrate_or_pathway_offset": "small_molecule",
}


def make_s09(
    run_id: str, mechanism_set: set[str], facts: dict[str, Optional[bool]], moi: str = "AR", extras: Optional[dict[str, Any]] = None
) -> dict[str, Any]:
    """An S09 object (raw dictionary) from S09's reference table, with its digest."""
    result = S09.fit(set(mechanism_set), facts)
    if result["decision"] == "abstain":
        block: dict[str, Any] = {"run_id": run_id, "decision": "abstain", "abstentions": [{"code": result["code"]}]}
    else:
        block = {
            "run_id": run_id,
            "decision": result["decision"],
            "direction": result["direction"],
            "mechanism": {"set": sorted(mechanism_set), "tier": 2, "moi": moi},
            "modalities": {key: result[key] for key in ("supported", "conditional", "not_applicable", "blocked", "not_offered")},
        }
        block["modalities"]["facts"] = dict(facts)
        block.update(copy.deepcopy(extras or {}))
    block["sha256"] = digest_of_raw(block)
    return block


def reach_map(tissue: str, modalities: list[str], verdicts: dict[str, str]) -> dict[str, Any]:
    """A 9b block (SB9 section 2 shape) with one cell per listed modality."""
    cells = []
    for modality in modalities:
        verdict = verdicts.get(modality, "not_assessable")
        conditions = (
            []
            if verdict == "not_assessable"
            else [
                {"id": "tissue_in_documented_reach", "state": "met", "strength": "assumed"},
                {"id": "target_expressed_in_tissue", "state": "met", "strength": None},
            ]
        )
        cells.append(
            {"modality": modality, "tissue": tissue, "family": FAMILY[modality], "verdict": verdict, "conditions": conditions,
             "flags": ["S09B-RULE_UNREVIEWED"] if verdict == "conditional" else []}
        )  # fmt: skip
    return {
        "rule_table": {"version": "SYN-0.1", "state": "draft", "signed_on": None},
        "inputs": {"cds_length_nt": 3100, "vector_capacity_nt": None},
        "cells": cells,
        "flags": ["S09B-RULE_UNREVIEWED"],
    }


def oligo_criteria(splice: str, exon: str, knockdown: str) -> dict[str, Any]:
    """A 9c block with the three approaches and their categories."""
    return {
        "mode": "class", "state": "prefill", "criteria_source": {"name": "SYNTHETIC placeholder criteria", "version": "SYN-1"},
        "approaches": [{"approach": "splice_correction", "category": splice}, {"approach": "exon_skipping", "category": exon},
                       {"approach": "rna_knockdown", "category": knockdown}],
        "flags": ["S09C-CLASS_MODE"],
    }  # fmt: skip


def gene_facts(cds: int, exons: int, span: int) -> dict[str, Any]:
    """Gene facts from the (synthetic) MANE Select pin."""
    return {
        "mane_select": f"SYNTH:TX_{cds}", "cds_length_nt": cds, "n_coding_exons": exons, "genomic_span_nt": span, "isoform_scope": "mane_select_only",
        "source": {"name": "MANE Select annotation pin (SF5)", "pin": 101, "asof": "exact"},
    }  # fmt: skip


S21_ECHO = {
    "epidemiology": {"band_per_100k": "0.1 to 1"},
    "population": {"frame": {"label": "individualized", "rule_id": "SYN-FRAME-1"},
                   "counts": {"unit": "independent_reported_observations", "lower_bound": True, "n_variant_observations": 2}},
    "therapy_triage": {"status": "NO_THERAPY_FOUND_IN_SCOPE", "rows": [], "scope": {"sources": ["synthetic_seed"], "searched_on": "2026-12-23"}},
}  # fmt: skip


def pm(number: int, date: Optional[str], title: str, types: list[str], found: list[str]) -> dict[str, Any]:
    """A synthetic literature record."""
    return {"id": f"SYN-PM-{number:04d}", "entry_date": date, "title": title, "pub_types": types, "retrieved_by": found}


def nct(number: int, date: Optional[str], study_type: str, enrollment: int, title: str, summary: str = "", references: tuple[str, ...] = ()) -> dict[str, Any]:
    """A synthetic registry record."""
    return {"id": f"SYN-NCT-{number:04d}", "first_posted": date, "study_type": study_type, "enrollment": enrollment, "title": title, "summary": summary,
            "references": list(references)}  # fmt: skip


def target(target_id: str, gene: str, s09: dict[str, Any], *, tissues: Optional[list[str]] = None, facts: Optional[dict[str, Any]] = None,
           s21: Optional[dict[str, Any]] = None, documents: Optional[list[str]] = None) -> dict[str, Any]:  # fmt: skip
    """One request target as a raw dictionary."""
    body: dict[str, Any] = {
        "target_id": target_id,
        "gene": {"symbol": gene, "ensembl": f"SYNTH:{gene}", "species": "human"},
        "disease": {"id": f"SYNTH:DIS_{gene.split('_')[1]}", "mesh": f"SYNTH-MESH-{gene.split('_')[1]}"},
        "s09": s09,
        "tissues": [TISSUE] if tissues is None else tissues,
    }
    if facts is not None:
        body["gene_facts"] = facts
    if s21 is not None:
        body["s21"] = s21
    if documents is not None:
        body["documents"] = documents
    return body


def make_example(run_id: str = RUN_ID, asof: str = ASOF) -> dict[str, Any]:
    """The seven-target worked example: request, replay fixtures (by target id) and the regulatory table, all synthetic."""
    t1_facts = {"residual_protein_or_premature_stop": True, "variant_alters_splicing_with_evidence": True, "pathway_context_available": True}
    t1_extras = {
        "mechanism_map": {"warnings": [{"code": "S09A-INCREASE_WITH_TS", "applies_to": ["augment_or_replace"]}]},
        "reach_map": reach_map(TISSUE, ["augment_or_replace", "potentiate_correct_readthrough", "redirect_splicing", "substrate_or_pathway_offset"],
                               {"augment_or_replace": "conditional", "redirect_splicing": "conditional"}),
        "oligo_criteria": oligo_criteria("partly_met", "not_met", "not_met"),
    }  # fmt: skip
    t2_extras = {
        "mechanism_map": {"warnings": []},
        "reach_map": reach_map(TISSUE, ["allele_selective_reduction", "total_reduction", "substrate_or_pathway_offset"],
                               {"allele_selective_reduction": "conditional", "total_reduction": "conditional"}),
        "oligo_criteria": oligo_criteria("not_met", "not_met", "partly_met"),
    }  # fmt: skip
    t6_extras = {
        "mechanism_map": {"warnings": []},
        "reach_map": reach_map(TISSUE, ["augment_or_replace", "potentiate_correct_readthrough", "redirect_splicing", "substrate_or_pathway_offset"],
                               {"augment_or_replace": "conditional"}),
        "oligo_criteria": oligo_criteria("cannot_assess", "cannot_assess", "not_met"),
    }  # fmt: skip
    forged = make_s09(run_id, {"LoF"}, {})
    recorded_digest = forged["sha256"]
    forged["modalities"]["blocked"].remove("total_reduction")  # a blocked row moved to supported after the run recorded its digest
    forged["modalities"]["supported"].append("total_reduction")
    targets = [
        target(
            "T1",
            "GENE_A",
            make_s09(run_id, {"LoF"}, t1_facts, "AR", t1_extras),
            facts=gene_facts(3100, 12, 45000),
            s21=S21_ECHO,
            documents=["US-PLAUSIBLE-MECHANISM-DRAFT", "US-INDIVIDUALIZED-ASO-DRAFT", "US-ORPHAN-DESIGNATION"],
        ),
        target("T2", "GENE_B", make_s09(run_id, {"GoF"}, {"heterozygous": True}, "AD", t2_extras), facts=gene_facts(5200, 20, 90000), s21=S21_ECHO),
        target("T3", "GENE_C", make_s09(run_id, set(), {})),
        target("T4", "GENE_D", make_s09(run_id, {"DN"}, {"heterozygous": False, "partial_loss_tolerated": False}, "AD"), facts=gene_facts(2400, 8, 20000)),
        target("T5", "GENE_E", make_s09(run_id, {"LoF"}, {}, "AR"), tissues=[], facts=gene_facts(1800, 6, 15000)),
        target("T6", "GENE_G", make_s09(run_id, {"LoF"}, {}, "AR", t6_extras), facts=gene_facts(4100, 15, 60000)),
        target("T7", "GENE_H", forged),
    ]
    run_record = {"run_id": run_id, "s09_sha256": {item["target_id"]: item["s09"]["sha256"] for item in targets}}
    run_record["s09_sha256"]["T7"] = recorded_digest
    request = {"case_ref": "SYNTH-S18-001", "purpose": "drug_development_research", "asof": asof, "run_record": run_record, "usage_today": 0,
               "egress_ceiling": "E2", "targets": targets}  # fmt: skip
    fixtures = {
        "T1": {
            "pubmed": {"status": "ok", "pin": 103, "records": [
                pm(1, "2024-05-02", "Synthetic report of a splice-switching antisense oligonucleotide in one child with GENE_A disease",
                   ["Case Reports", "Journal Article"], ["gene"]),
                pm(2, "2023-09-10", "Synthetic review of exon skipping across recessive disorders", ["Review"], ["disease"]),
                pm(3, "2026-02-11", "Synthetic AAV gene addition in a mouse model of GENE_A disease", ["Journal Article"], ["gene"]),
                pm(4, "2027-03-01", "Synthetic post-dated record on exon skipping in GENE_A disease", ["Journal Article"], ["gene"]),
                pm(5, "2022-01-15", "Synthetic natural history of GENE_A disease", ["Journal Article"], ["gene", "disease"]),
                pm(6, "2025-04-04", "Synthetic antisense strand transcript in GENE_A expression biology", ["Case Reports"], ["gene"]),
            ]},
            "registry": {"status": "ok", "records": [
                nct(1, "2025-03-01", "interventional", 1, "Synthetic personalized splice-switching oligonucleotide for GENE_A disease",
                    references=("SYN-PM-0001",)),
                nct(2, "2025-08-20", "interventional", 24, "Synthetic phase 1/2 study of CODE-77 in GENE_A disease", "Synthetic investigational therapy"),
                nct(3, "2024-02-02", "observational", 60, "Synthetic natural history study of GENE_A disease"),
            ]},
        },
        "T2": {
            "pubmed": {"status": "ok", "pin": 103, "records": [
                pm(7, "2025-10-10", "Synthetic AAV gene addition for GENE_B disease", ["Journal Article"], ["gene"]),
                pm(8, "2026-05-05", "Synthetic allele-specific antisense oligonucleotides in two patients with GENE_B disease",
                   ["Case Reports"], ["gene", "disease"]),
            ]},
            "registry": {"status": "ok", "records": [nct(4, "2026-01-12", "interventional", 12, "Synthetic gapmer antisense study in GENE_B disease")]},
        },
        "T6": {"pubmed": {"status": "error", "records": []}, "registry": {"status": "ok", "records": []}},
    }  # fmt: skip
    regulatory_table = {
        "table_version": "SYN-reg-0.1", "pin": 102,
        "rows": [{"id": reg_id, "recorded_at": "2026-12-23", "verified": True, "signed_off": False}
                 for reg_id in ("US-ORPHAN-DESIGNATION", "US-PLAUSIBLE-MECHANISM-DRAFT", "US-INDIVIDUALIZED-ASO-DRAFT")],
    }  # fmt: skip
    return {"_label": LABEL, "request": request, "precedent_fixtures": fixtures, "regulatory_table": regulatory_table}
