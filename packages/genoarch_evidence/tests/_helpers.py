"""Shared builders for the tests. Everything here is SYNTHETIC: invented variants, genes and scores."""

from __future__ import annotations

import copy
import importlib.machinery
import importlib.util
import json
from pathlib import Path
from typing import Any, Optional

PACKAGE_DIR = Path(__file__).resolve().parent.parent
EXAMPLES = PACKAGE_DIR / "examples"
SPEC_EXAMPLES = Path(__file__).resolve().parent / "spec_examples"
DOI = "doi:10.1000/synthetic.0001"
# Built from pieces so that no file of the package holds a literal address-shaped string (the hygiene test scans every file).
ADDRESS_LIKE = "a" + chr(64) + "b" + chr(46) + "example"


def load_reference():
    """The specification's reference file `s04_reference.py`, loaded from its verbatim copy. The copy is stored with a `.txt` ending so that the repository's
    lint does not read it as package code (its late import would be flagged); the bytes are the specification's own."""
    loader = importlib.machinery.SourceFileLoader("s04_reference_copy", str(SPEC_EXAMPLES / "s04_reference.py.txt"))
    spec = importlib.util.spec_from_loader("s04_reference_copy", loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def load_example(name: str = "example_input.synthetic.json") -> dict[str, Any]:
    data = json.loads((EXAMPLES / name).read_text(encoding="utf-8"))
    return {k: v for k, v in data.items() if not k.startswith("_")}


def variant(
    vid: str = "12-100000100-G-A",
    consequence: str = "missense_variant",
    gene: str = "GENE_B",
    *,
    freq: Optional[dict] = "rare",
    scores: Optional[dict] = None,
    **vep: Any,
) -> dict[str, Any]:
    """One synthetic S03 variant. `freq="rare"` gives RARE_RESOLVED with PM2 eligible; pass a dict to set it, None to leave it out."""
    if freq == "rare":
        freq = {"dataset": "gnomad_r4", "state": "RARE_RESOLVED", "pm2_eligible": True, "ba1_candidate": False, "bs1_candidate": False}
    block: dict[str, Any] = {"id": vid, "vep": {"gene": gene, "consequence": consequence, **vep}, "scores": scores if scores is not None else {}}
    if freq is not None:
        block["freq"] = freq
    return block


def make_input(variants: Optional[list[dict]] = None, **overrides: Any) -> dict[str, Any]:
    base = {
        "case_id": "SYN-0002",
        "build": "GRCh38",
        "variants": variants or [variant(scores={"alphamissense": 0.93, "esm1b": -13.0})],
        "params": {"primary_predictor": "alphamissense", "second_predictor": "esm1b", "licence_mode": "open_only"},
    }
    params = overrides.pop("params", None)
    base.update(overrides)
    if params:
        base["params"] = {**base["params"], **params}
    return copy.deepcopy(base)


def person_item(code: str = "PS2", vid: str = "12-100000100-G-A", strength: str = "strong", **extra: Any) -> dict[str, Any]:
    item = {
        "variant": vid,
        "code": code,
        "strength": strength,
        "citation": "pmid:12345678",
        "as_of": "2026-01-15",
        "origin": "person",
        "asserted_by_ref": "rev_a",
    }
    item.update(extra)
    return item
