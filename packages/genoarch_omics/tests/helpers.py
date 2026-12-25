"""Shared test helpers: loaders for the SYNTHETIC example files and small builders (every value is invented; see the file headers)."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Optional

from genoarch_omics import CalibrationTable, S07Input, parse_model

PACKAGE_DIR = Path(__file__).resolve().parent.parent
EXAMPLES = PACKAGE_DIR / "examples"
FIXTURES = Path(__file__).resolve().parent / "fixtures"


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def golden_output() -> dict[str, Any]:
    """The golden S07 output without its SYNTHETIC header (the strict output model has no header field)."""
    return {key: value for key, value in read_json(EXAMPLES / "S07_output.golden.json").items() if key not in ("_label", "_synthetic")}


def example_input_raw() -> dict[str, Any]:
    return read_json(EXAMPLES / "S07_input.synthetic.json")


def example_calibration_raw() -> dict[str, Any]:
    return read_json(EXAMPLES / "S07_calibration.synthetic.json")


def load_bundle(raw: Optional[dict[str, Any]] = None) -> S07Input:
    return parse_model(S07Input, copy.deepcopy(raw if raw is not None else example_input_raw()), allow_synthetic_header=True)


def load_calibration(raw: Optional[dict[str, Any]] = None) -> CalibrationTable:
    return parse_model(CalibrationTable, copy.deepcopy(raw if raw is not None else example_calibration_raw()), allow_synthetic_header=True)


REFERENCE = {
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


def single_lane_input(
    lane: str = "expression",
    *,
    mechanism: str = "LoF_NMD",
    p: float = 0.9,
    row: Optional[dict[str, Any]] = None,
    qc: Optional[dict[str, Any]] = None,
    candidates: Optional[list[dict[str, Any]]] = None,
    reference: Optional[dict[str, Any]] = None,
    **top: Any,
) -> dict[str, Any]:
    """A one-lane synthetic input. Defaults: candidate c1 with prior 0.6, one expression row with a clean result (large p)."""
    row = row or {"candidate_id": "c1", "p": p, "effect": -0.03, "mu": 380.0, "phi": 0.02}
    raw = {
        "_synthetic": True,
        "_label": "SYNTHETIC, not a real person. Invented test input.",
        "case_id": "SYN-TEST",
        "knowledge_asof": "2026-12-23",
        "assay_date": "2026-10-01",
        "tissue": "cultured_fibroblast",
        "nota_prior": 0.1,
        "candidates": candidates
        or [
            {"id": "c1", "gene_symbol": "GENE_A", "variant": None, "prior": 0.6, "mechanism": mechanism, "s04_bin": None, "expected_fc": 0.5},
            {"id": "c2", "gene_symbol": "GENE_B", "variant": None, "prior": 0.3, "mechanism": "GoF_DN", "s04_bin": None, "expected_fc": None},
        ],
        "lanes": [
            {
                "lane": lane,
                "pipeline": {"tool": "synthetic-tool", "version": "SYNTHETIC", "params_sha256": "SYNTHETIC"},
                "reference": reference or dict(REFERENCE),
                "qc": qc if qc is not None else {"dna_rna_concordance": 0.97, "outlier_sample": False},
                "rows": [row],
            }
        ],
    }
    raw.update(top)
    return raw


def flat_calibration(
    power_cal_lo: float,
    *,
    xs: int = 40,
    ns: int = 40,
    xf: int = 0,
    nf: int = 200,
    cell_id: str = "expr|LoF_NMD|cultured_fibroblast",
    released: bool = True,
    sources: str = "2022-06-01",
    fixed: Optional[float] = None,
) -> dict[str, Any]:
    """A calibration table whose power map is flat, so a test can set the calibrated power lower bound directly."""
    cell: dict[str, Any] = {"cell_id": cell_id, "xs": xs, "ns": ns, "xf": xf, "nf": nf, "sources_published_at": sources}
    if fixed is not None:
        cell["power_cal_lo_fixed"] = fixed
    return {
        "_synthetic": True,
        "_label": "SYNTHETIC, not real calibration. Invented test table.",
        "version": "syn-flat",
        "released": released,
        "power_steps": [{"min_model_power": 0.0, "calibrated_lower": power_cal_lo}],
        "cells": [cell],
    }
